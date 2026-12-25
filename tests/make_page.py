"""Sınama sayfasını üretir (tests/page.png): Do majör gam ve arpej, telifsiz. verovio ve playwright gerekir."""
import os

RIGHT = ["C4 D4 E4 F4", "G4 A4 B4 C5", "C5 B4 A4 G4", "F4 E4 D4 C4", "C4 E4 G4 C5", "C5 G4 E4 C4", "D4 F4 A4 F4", "E4 G4 C5 G4", "F4 A4 C5 A4", "G4 B4 D5 B4", "C5 A4 F4 D4", "C4 E4 G4 C5"]
LEFT = ["C3 G3", "C3 E3", "E3 C3", "G2 C3", "C3 E3", "E3 C3", "D3 F3", "C3 E3", "F3 A3", "G3 B3", "F3 D3", "C3 C3"]


def note(p, dur, typ, staff):
    return f"<note><pitch><step>{p[0]}</step><octave>{p[1]}</octave></pitch><duration>{dur}</duration><voice>{staff}</voice><type>{typ}</type><staff>{staff}</staff></note>"


def measure(i):
    head = "<attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><staves>2</staves><clef number='1'><sign>G</sign><line>2</line></clef><clef number='2'><sign>F</sign><line>4</line></clef></attributes>" if i == 0 else ""
    brk = "<print new-system='yes'/>" if i and i % 4 == 0 else ""
    return f"<measure number='{i + 1}'>{brk}{head}" + "".join(note(p, 1, "quarter", 1) for p in RIGHT[i].split()) + "<backup><duration>4</duration></backup>" + "".join(note(p, 2, "half", 2) for p in LEFT[i].split()) + "</measure>"


if __name__ == "__main__":
    import verovio
    from playwright.sync_api import sync_playwright

    here = os.path.dirname(os.path.abspath(__file__))
    xml = "<?xml version='1.0'?><score-partwise version='3.1'><part-list><score-part id='P1'><part-name></part-name></score-part></part-list><part id='P1'>" + "".join(map(measure, range(len(RIGHT)))) + "</part></score-partwise>"
    tk = verovio.toolkit()
    tk.setOptions({"pageWidth": 2100, "pageHeight": 1700, "scale": 60, "breaks": "encoded", "header": "none", "footer": "none"})
    tk.loadData(xml)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1400, "height": 1300})
        pg.set_content(f"<style>body{{margin:0;background:#fff}}h1{{font:44px serif;text-align:center;margin:60px 0 10px}}svg{{display:block;margin:0 70px}}</style><h1>Practice Scale</h1>{tk.renderToSVG(1)}")
        pg.screenshot(path=os.path.join(here, "page.png"))
        b.close()
