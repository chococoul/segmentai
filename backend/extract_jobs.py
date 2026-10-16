import re

with open(
    "jobs.txt",
    "r",
    encoding="utf-8"
) as f:
    text = f.read()

titles = re.findall(
    r"\n([^\n]+)\nDate de Publication:",
    text
)

print(titles)
