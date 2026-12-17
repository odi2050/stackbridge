"""Optimistic, versioned multi-user text editing with conservative three-way merge."""
from datetime import timedelta
from difflib import SequenceMatcher
from django.db import OperationalError, transaction
from django.db.models import Q
from django.utils import timezone
from .models import CollaborativeDraft, DraftPresence, DraftRevision

MAX_DRAFT_CHARS = 100000
HISTORY_LIMIT = 80
PRESENCE_TTL = timedelta(seconds=35)


class RevisionConflict(Exception):
    pass


def edits(base, changed):
    if base == changed:
        return []
    prefix = 0
    common = min(len(base), len(changed))
    while prefix < common and base[prefix] == changed[prefix]:
        prefix += 1
    suffix = 0
    while suffix < common - prefix and base[len(base) - 1 - suffix] == changed[len(changed) - 1 - suffix]:
        suffix += 1
    before, after = base[prefix:len(base) - suffix], changed[prefix:len(changed) - suffix]
    # Bound CPU costs for large changes; overlapping coarse changes are flagged, never silently overwritten.
    if len(before) * len(after) > 4000000:
        return [(prefix, len(base) - suffix, after)]
    return [(prefix + i, prefix + j, after[k:l]) for tag, i, j, k, l in
            SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if tag != "equal"]


def overlaps(a, b):
    i, j, _ = a
    k, l, _ = b
    if i == j and k == l:
        return i == k
    if i == j:
        return k < i < l
    if k == l:
        return i < k < j
    return max(i, k) < min(j, l)


def merge(base, current, local):
    """Merge independent edits relative to the same base. Return conflict for overlap."""
    if current == local or local == base:
        return current
    if current == base:
        return local
    theirs, ours = edits(base, current), edits(base, local)
    combined = list(theirs)
    for ours_edit in ours:
        if ours_edit in theirs:
            continue
        if any(overlaps(ours_edit, theirs_edit) for theirs_edit in theirs):
            raise RevisionConflict("Modifications concurrentes sur le même passage.")
        combined.append(ours_edit)
    result = base
    for start, end, value in sorted(combined, key=lambda x: (x[0], x[1]), reverse=True):
        result = result[:start] + value + result[end:]
    if len(result) > MAX_DRAFT_CHARS:
        raise RevisionConflict("Le texte fusionné dépasse la limite.")
    return result


def editable_drafts(user):
    return CollaborativeDraft.objects.filter(Q(document__owner=user) |
        Q(document__shares__recipient=user, document__shares__can_edit=True)).distinct()


def create_draft(doc, user, content):
    if not content or len(content) > MAX_DRAFT_CHARS:
        raise ValueError(f"Le brouillon doit contenir 1 à {MAX_DRAFT_CHARS:,} caractères. Découpez un document plus volumineux.")
    with transaction.atomic():
        draft, created = CollaborativeDraft.objects.get_or_create(document=doc, defaults={"content": content, "updated_by": user})
        if created:
            DraftRevision.objects.create(draft=draft, revision=0, content=content, author=user)
    return draft


def update_draft(draft_id, user, base_revision, local_text, allow_merge=True):
    if type(base_revision) is not int or base_revision < 0 or not isinstance(local_text, str) or len(local_text) > MAX_DRAFT_CHARS:
        raise ValueError("Révision ou taille du texte invalide.")
    for _ in range(4):
        draft = editable_drafts(user).filter(pk=draft_id).first()
        if not draft:
            raise PermissionError("Accès d'édition retiré.")
        if draft.revision == base_revision:
            text = local_text
        else:
            if not allow_merge:
                raise RevisionConflict("Le brouillon a changé. Rechargez avant de restaurer.")
            ancestor = DraftRevision.objects.filter(draft=draft, revision=base_revision).first()
            if ancestor is None:
                raise RevisionConflict("La révision de départ n'est plus disponible.")
            text = merge(ancestor.content, draft.content, local_text)
        if text == draft.content:
            return draft
        try:
            with transaction.atomic():
                # CAS and authorization are both checked in the update itself.
                changed = editable_drafts(user).filter(pk=draft.pk, revision=draft.revision).update(
                    content=text, revision=draft.revision + 1, updated_at=timezone.now(), updated_by=user)
                if not changed:
                    continue
                new_revision = draft.revision + 1
                DraftRevision.objects.create(draft=draft, revision=new_revision, content=text, author=user)
                DraftRevision.objects.filter(draft=draft, revision__lt=new_revision - HISTORY_LIMIT + 1).delete()
            draft.refresh_from_db()
            return draft
        except OperationalError:
            # SQLite may have a short competing write. A subsequent sync retries safely.
            continue
    raise RevisionConflict("Le brouillon a changé plusieurs fois. Réessayez.")


def heartbeat(draft, user):
    now = timezone.now()
    # Polling is frequent, but presence writes are throttled.
    if not DraftPresence.objects.filter(draft=draft, user=user, last_seen__gt=now - timedelta(seconds=10)).exists():
        DraftPresence.objects.update_or_create(draft=draft, user=user)
    people = DraftPresence.objects.filter(draft=draft, last_seen__gt=now - PRESENCE_TTL, user__is_active=True).filter(
        Q(user=draft.document.owner) | Q(user__shared_documents__document=draft.document)).select_related("user").distinct()
    return [{"name": p.user.get_full_name() or p.user.username, "self": p.user_id == user.pk} for p in people[:50]]
