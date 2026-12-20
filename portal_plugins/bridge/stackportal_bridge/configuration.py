from portal_integrations.configuration import AI, BOOKSTACK, WRITE
from stackportal.configuration import Field

SECTIONS = (
    ("bridge", "StackBridge", (
        Field("OCR_LANG", "Langues OCR séparées par +", default="fra+eng"),
        Field("STACKPORTAL_BRIDGE_LEVEL", "Niveau IA par défaut",
              default="structure", advanced=True, choices=(("light", "Correction légère"),
              ("structure", "Restructuration"), ("enrich", "Enrichissement"))),
    )),
    BOOKSTACK, WRITE, AI,
)
