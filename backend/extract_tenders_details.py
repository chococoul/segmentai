import re
import json

def fix_encoding(text):
    try:
        return text.encode("cp1252").decode("utf-8")
    except:
        return text
with open(
    "tenders.txt",
    "r",
    encoding="utf-8"
) as f:
    text = f.read()

pattern = re.compile(
    r"(?P<title>.*?)"
    r"Date de Publication:\s*(?P<publication>.*?)\n"
    r"Date Limite:\s*(?P<deadline>.*?)\n"
    r".*?"
    r"Par\s+(?P<organization>.*?)\n",
    re.DOTALL
)

tenders = []

for match in pattern.finditer(text):

    title = match.group("title").strip().split("\n")[-1]

    if (
        len(title) < 5
        or "Accueil" in title
        or "Appels d'offres" in title
        or "Affichage de" in title
    ):
        continue

    tenders.append(
        {
            "title": fix_encoding(title),
            "publication_date": fix_encoding(
                match.group("publication").strip()
            ),
            "deadline": fix_encoding(
                match.group("deadline").strip()
            ),
            "organization": fix_encoding(
                match.group("organization").strip()
            )
        }
    )

with open(
    "tenders.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(
        tenders,
        f,
        ensure_ascii=False,
        indent=4
    )

print(f"{len(tenders)} appels d'offres extraits !!!")
print(tenders[0]["title"])