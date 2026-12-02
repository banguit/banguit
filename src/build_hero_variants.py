"""Run python3 src/build_hero_variants.py after editing a scene or theme, or rebuilding assets/hero.svg.

The original rendered hero supplies the profile copy, typeset terminal session,
socket position and animation times for the comparison assets.
"""

from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SCENES = ROOT / "src" / "scenes"
THEMES = ROOT / "src" / "themes"
CLASSIC_KITTEN = "packet-panic-belly-up-classic"
VARIANTS = ("night-shift", "packet-panic", CLASSIC_KITTEN)
SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])

# The original terminal uses a separate ink for each part of the prompt and output.
TERMINAL_INKS = {
    "#EDEFFA": "type", "#B3B8D6": "body", "#8389AD": "quiet", "#4D5379": "punctuation",
    "#A78BFA": "directory", "#67E8F9": "field", "#5EEAD4": "login", "#C4B5FD": "cursor",
}


def use(identifier, **attributes):
    return ET.Element(SVG + "use", {"href": f"#{identifier}", **attributes})


def style_terminal(card, radius):
    terminal = card.find(f"{SVG}g[@class='rise']")
    for element in terminal.iter():
        ink = TERMINAL_INKS.get(element.get("fill"))
        if ink:
            element.set("fill", f"var(--{ink}, {element.get('fill')})")

    terminal.remove(terminal.find(f"{SVG}rect[@filter='url(#soft)']"))
    terminal.insert(0, use("theme-window-case"))
    window = terminal.find(f"{SVG}g[@clip-path='url(#window)']")
    screen, titlebar, divider = window.findall(SVG + "rect")
    screen.set("fill", "var(--screen)")
    screen.set("fill-opacity", "1")
    titlebar.set("fill", "var(--titlebar)")
    divider.set("fill", "var(--divider)")
    divider.set("fill-opacity", "1")
    for title in window.iter(SVG + "path"):
        title.set("fill", "var(--bar-ink)")
    for light in window.findall(SVG + "circle"):
        window.remove(light)
    window.append(use("theme-window-trim"))
    frame = terminal.find(f"{SVG}rect[@stroke='url(#window-edge)']")
    frame.set("rx", radius)
    frame.set("stroke", "var(--window-edge)")
    frame.set("stroke-width", "2")


def apply_theme(hero, card, theme):
    defs = hero.find(SVG + "defs")
    defs.extend(theme.find(SVG + "defs"))
    style = hero.find(SVG + "style")
    style.text += theme.find(SVG + "style").text

    # The profile card paints its paper and aurora underneath the rack.
    for element in card.findall(SVG + "rect"):
        card.remove(element)
    card.insert(0, use("theme-backdrop"))
    hero.find(f"{SVG}rect[@stroke='url(#border)']").set("stroke", "var(--card-edge)")

    given = card.find(f"{SVG}path[@class='rise d2']")
    family = card.find(f"{SVG}g[@class='rise d3']")
    for element, outline, word in ((given, given, "given"), (family, family.find(SVG + "path"), "family")):
        identifier = f"profile-{word}-outline"
        if theme.find(f".//{SVG}use[@href='#{identifier}']") is not None:
            ET.SubElement(defs, SVG + "path", {"id": identifier, "d": outline.get("d")})
        entrance = element.get("class")
        element.clear()
        element.tag = SVG + "g"
        element.set("class", entrance)
        element.append(use("theme-first-name" if word == "given" else "theme-last-name"))

    first_subtitle = card.find(f"{SVG}g[@class='rise d4']")
    second_subtitle = card.find(f"{SVG}g[@class='rise d5']")
    card.insert(list(card).index(first_subtitle), use("theme-subtitle-art", **{"class": "rise d4"}))
    for line in (first_subtitle, second_subtitle):
        for run in line:
            ink = "separator" if run.get("fill") == "#A78BFA" else "subtitle"
            run.set("fill", f"var(--{ink})")

    radius = theme.get("data-window-radius")
    defs.find(f"{SVG}clipPath[@id='window']/{SVG}rect").set("rx", radius)
    style_terminal(card, radius)
    link = card.find(f"{SVG}path[@class='link']")
    link.set("stroke", "var(--connection)")
    link.set("stroke-opacity", ".85")
    link.set("stroke-width", "2")
    for marker in card.findall(SVG + "circle"):
        marker.set("fill", "var(--connection)")
    # The terminal's thicker case overlaps the cable. Paint its socket on the lip.
    source = card.find(f"{SVG}circle[@class='k']")
    card.remove(source)
    source.set("stroke", "var(--window-edge)")
    source.set("stroke-width", "2")
    source.set("r", "4")
    card.find(f"{SVG}g[@class='rise']").append(source)


def install_scene(hero, card, scene):
    rack = next(
        group for group in card.findall(f"{SVG}g")
        if group.find(f"{SVG}path[@class='flash']") is not None
    )
    _, endpoint = card.findall(f"{SVG}circle[@class='k']")
    socket = scene.find(".//*[@data-socket]")
    for axis in ("x", "y"):
        center = f"c{axis}"
        scene.set(axis, f"{float(endpoint.get(center)) - float(socket.get(center)):g}")
    scene.set("style", endpoint.get("style").replace("animation-delay:", "--connect:"))

    # Each flash in the original traces the front of one chassis. The rack
    # paints those chassis from the bottom up, with its plain plinth first.
    _, monitor, k3s, gpu = rack.findall(f"{SVG}g[@class='drop']")
    flashes = rack.findall(f"{SVG}path[@class='flash']")
    for role, unit in (("monitor", monitor), ("k3s", k3s), ("gpu", gpu)):
        faces = {path.get("d") for path in unit.findall(f"{SVG}path")}
        starts = dict.fromkeys(
            flash.get("style").removeprefix("animation-delay:")
            for flash in flashes if flash.get("d") in faces
        )
        if starts:
            light = scene.find(f".//*[@data-activity='{role}']")
            ET.SubElement(light, SVG + "animate", {
                "attributeName": "opacity", "values": "0;1;0", "keyTimes": "0;0.16;1",
                "dur": ".65s", "begin": ";".join(starts),
            })

    index = list(card).index(rack)
    card.remove(rack)
    card.insert(index, scene)
    title = scene.find(SVG + "title")
    desc = scene.find(SVG + "desc")
    scene.remove(title)
    scene.remove(desc)
    title.text = f"Dmytro Antonenko — {title.text}"
    hero.insert(0, title)
    hero.insert(1, desc)


def load_scene(name):
    if name != CLASSIC_KITTEN:
        return ET.parse(SCENES / f"{name}.svg").getroot(), name

    art = ET.parse(SCENES / "packet-panic-belly-up.svg").getroot()
    scene = ET.parse(SCENES / "packet-panic.svg").getroot()
    for tag in ("title", "desc"):
        scene.find(SVG + tag).text = art.find(SVG + tag).text
    style = scene.find(SVG + "style")
    style.text += "".join(sheet.text for sheet in art.findall(SVG + "style"))

    definitions = scene.find(SVG + "defs")
    for drawing in art.find(SVG + "defs"):
        earlier = definitions.find(f"*[@id='{drawing.get('id')}']")
        if earlier is not None:
            definitions.remove(earlier)
        definitions.append(drawing)

    # The tabby's contact shadow sits immediately underneath it on the rack lid.
    tabby = scene.find(f"{SVG}g[@class='press-sprawl']")
    index = list(scene).index(tabby)
    scene[index - 1 : index + 1] = [art.find(SVG + "path"), art.find(f"{SVG}g[@class='press-sprawl']")]

    kitten = scene.find(f".//{SVG}g[@class='press-cat']")
    head = kitten.find(f"{SVG}g[@class='press-head']")
    face = head.find(f"{SVG}g[@class='press-head-tilt']")
    # Apply the original sleeping proportions inside both neck rotations.
    # A head tilt then preserves the width and height of the drawing.
    ink = art.find(".//*[@data-slot='black-face']")
    ink.extend(face[:])
    face[:] = [ink]

    # Keep the classic body's squash and stretch from resizing the head.
    layer = scene.find(f".//{SVG}g[@class='press-cat']/..")
    neck = ET.Element(SVG + "g", {"class": "stretch-classic-head",
                                 "stroke-linecap": "round", "stroke-linejoin": "round"})
    kitten.remove(head)
    neck.append(head)
    layer.insert(list(layer).index(kitten) + 1, neck)
    return scene, "packet-panic"


def main():
    original = ET.parse(ASSETS / "hero.svg").getroot()
    for name in VARIANTS:
        hero = deepcopy(original)
        card = hero.find(f"{SVG}g[@clip-path='url(#card)']")
        scene, theme = load_scene(name)
        install_scene(hero, card, scene)
        apply_theme(hero, card, ET.parse(THEMES / f"{theme}.svg").getroot())
        output = ASSETS / f"hero-{name}.svg"
        output.write_text(ET.tostring(hero, encoding="unicode") + "\n", encoding="utf-8")
        print(output.relative_to(ROOT))


if __name__ == "__main__":
    main()
