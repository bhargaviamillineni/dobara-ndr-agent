"""Split a typed address into line1 and landmark."""
import re

LEAD = r"(address|galat|missing|गलत|தவறு|it is|sorry)"
NEAR = [r"^(?:near|landmark)\s+(.+)$", r"^(.+?)\s+(?:ke paas|के पास|அருகில்)$"]


def parse(text):
    rest = text.strip()
    while True:  # drop opening sentences such as "The address is wrong."
        m = re.match(r"^([^0-9,]*?[.।:])\s+(.*)$", rest)
        if not m or not re.search(LEAD + "|full address", m[1], re.I):
            break
        rest = m[2]
    rest = re.sub(r"^it is\s+", "", rest, flags=re.I)
    line, landmark = [], None
    for part in (p.strip(" .।") for p in rest.split(",")):
        if not part or re.search(r"(?<!\d)\d{5,6}(?!\d)", part):
            continue  # the pincode part is read separately
        hit = next((m for p in NEAR if (m := re.match(p, part, re.I))), None)
        if hit:
            landmark = hit[1]
        else:
            line.append(part)
    return ", ".join(line), landmark
