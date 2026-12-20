from portal_integrations.configuration import AI, BOOKSTACK, READ
from stackportal.configuration import Field

SECTIONS = (
    ("learn", "StackLearn", (
        Field("STACKPORTAL_LEARN_AUDIENCE", "Public proposé par défaut", default="adultes en formation"),
        Field("STACKPORTAL_LEARN_QUESTIONS", "Nombre de questions proposé", default="5",
              choices=(("3", "3 questions"), ("5", "5 questions"), ("8", "8 questions"))),
    )),
    BOOKSTACK, READ, AI,
)
