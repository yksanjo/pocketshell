"""Builds the pocketshell User Manual PDF. Usage: python3 make_manual.py out.pdf"""
"""Builds the pocketshell consumer quick-start guide PDF."""
import sys
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table,
                                TableStyle, PageBreak, Flowable, KeepTogether, NextPageTemplate)
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

OUT = sys.argv[1]
URL = "https://yksanjo.github.io/pocketshell/"

pdfmetrics.registerFont(TTFont("Uni", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"))

INK = colors.HexColor("#0d1117")
PANEL = colors.HexColor("#161b22")
GREEN = colors.HexColor("#2ea043")
BLUE = colors.HexColor("#58a6ff")
SOFT = colors.HexColor("#f3f6f9")
LINE = colors.HexColor("#d0d7de")
DIM = colors.HexColor("#57606a")
WARN_BG = colors.HexColor("#fff8e5")
WARN = colors.HexColor("#9a6700")

W, H = letter
M = 0.8 * inch

body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=12.5, textColor=DIM)
h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=22, leading=27, textColor=INK, spaceAfter=4)
lead = ParagraphStyle("lead", parent=body, fontSize=12, leading=17, textColor=DIM, spaceAfter=14)
h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=INK, spaceBefore=6, spaceAfter=6)
h3 = ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK, spaceAfter=3)
code = ParagraphStyle("code", fontName="Courier-Bold", fontSize=10, leading=14, textColor=colors.white)
cell = ParagraphStyle("cell", parent=body, fontSize=9.5, leading=13, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
keyst = ParagraphStyle("key", fontName="Uni", fontSize=11, leading=13, alignment=TA_CENTER, textColor=INK)


def P(t, s=body):
    return Paragraph(t, s)


class StepHeader(Flowable):
    """Green numbered circle + step title."""
    def __init__(self, n, title, sub=""):
        super().__init__()
        self.n, self.title, self.sub = n, title, sub
        self.height = 40 if sub else 32

    def wrap(self, aw, ah):
        self.width = aw
        return aw, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(GREEN)
        c.circle(15, self.height - 16, 15, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 15)
        c.drawCentredString(15, self.height - 21, str(self.n))
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 15)
        c.drawString(42, self.height - 15, self.title)
        if self.sub:
            c.setFillColor(DIM)
            c.setFont("Helvetica", 9.5)
            c.drawString(42, self.height - 30, self.sub)


def codebox(lines, note=None):
    rows = [[P(l.replace("<", "&lt;"), code)] for l in lines]
    t = Table(rows, colWidths=[W - 2 * M - 30])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, -1), (-1, -1), 9),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    out = [Indent(t)]
    if note:
        out.append(Indent(P(note, small)))
    return out


def screenbox(lines):
    st = ParagraphStyle("scr", fontName="Courier", fontSize=8.5, leading=11.5, textColor=colors.HexColor("#c9d1d9"))
    rows = [[P(l.replace("<", "&lt;").replace(" ", "&nbsp;"), st)] for l in lines]
    t = Table(rows, colWidths=[W - 2 * M - 30])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.black),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 0.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
        ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    return Indent(t)


def callout(text, kind="tip"):
    bg, fg, label = (colors.HexColor("#ddf4ff"), colors.HexColor("#0550ae"), "TIP") if kind == "tip" else (WARN_BG, WARN, "NOTE")
    t = Table([[P(f'<font color="{fg.hexval()}"><b>{label}</b></font>&nbsp;&nbsp;{text}', cell)]], colWidths=[W - 2 * M - 30])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    return Indent(t)


class Indent(Flowable):
    def __init__(self, f, left=30):
        super().__init__()
        self.f, self.left = f, left

    def wrap(self, aw, ah):
        w, h = self.f.wrap(aw - self.left, ah)
        self.width, self.height = w + self.left, h
        return self.width, h

    def draw(self):
        self.f.drawOn(self.canv, self.left, 0)


def numbered(items):
    rows = [[P(f"<b>{i}.</b>", cell), P(t, cell)] for i, t in enumerate(items, 1)]
    t = Table(rows, colWidths=[18, W - 2 * M - 48])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    return Indent(t)


def qr(url, size):
    w = QrCodeWidget(url)
    b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(w)
    return d


class QRFlow(Flowable):
    def __init__(self, url, size):
        super().__init__()
        self.url, self.size = url, size

    def wrap(self, aw, ah):
        return self.size, self.size

    def draw(self):
        renderPDF.draw(qr(self.url, self.size), self.canv, 0, 0)


# ---------- page decorations ----------
def cover(c, doc):
    c.saveState()
    c.setFillColor(INK)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    # glow line between laptop and phone
    cx, cy = W / 2, H * 0.52
    # laptop
    c.setStrokeColor(colors.HexColor("#30363d")); c.setLineWidth(2)
    c.setFillColor(PANEL)
    c.roundRect(cx - 230, cy - 50, 190, 120, 8, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.roundRect(cx - 220, cy - 40, 170, 100, 4, stroke=0, fill=1)
    c.setFillColor(PANEL)
    c.roundRect(cx - 250, cy - 62, 230, 12, 4, stroke=1, fill=1)
    c.setFont("Courier-Bold", 9); c.setFillColor(GREEN)
    for i, l in enumerate(["$ pocketshell host", "Waiting for your", "phone...", ""]):
        c.drawString(cx - 212, cy + 44 - i * 13, l)
    # phone
    c.setFillColor(PANEL)
    c.roundRect(cx + 70, cy - 70, 100, 190, 16, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.roundRect(cx + 78, cy - 58, 84, 160, 8, stroke=0, fill=1)
    c.setFillColor(GREEN); c.setFont("Courier-Bold", 8)
    for i, l in enumerate(["$ uptime", "up 12 days", "$ ping -c1", "  1.1.1.1", "64 bytes...", "$ _"]):
        c.drawString(cx + 84, cy + 88 - i * 12, l)
    # link
    c.setStrokeColor(BLUE); c.setLineWidth(2); c.setDash(4, 4)
    c.line(cx - 35, cy + 10, cx + 65, cy + 10)
    c.setDash()
    c.setFillColor(BLUE)
    c.circle(cx + 15, cy + 10, 13, stroke=0, fill=1)
    c.setFillColor(INK); c.setFont("Uni", 13)
    c.drawCentredString(cx + 15, cy + 5.5, "🔒" if False else "✓")
    c.setFillColor(colors.HexColor("#8b949e")); c.setFont("Helvetica", 8.5)
    c.drawCentredString(cx + 15, cy - 12, "end-to-end encrypted")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 46)
    c.drawCentredString(W / 2, H - 2.0 * inch, "pocketshell")
    c.setFont("Helvetica", 15); c.setFillColor(colors.HexColor("#c9d1d9"))
    c.drawCentredString(W / 2, H - 2.45 * inch, "Your computer's terminal, in your pocket.")
    c.setFillColor(GREEN)
    c.drawCentredString(W / 2, H - 2.75 * inch, "Private by design. No accounts. No open ports.")

    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(W / 2, 2.4 * inch, "User Manual")
    c.setFont("Helvetica", 11); c.setFillColor(colors.HexColor("#8b949e"))
    c.drawCentredString(W / 2, 2.1 * inch, "Setup, everyday use and troubleshooting  ·  iPhone, Android, Mac, Linux")
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(W / 2, 0.6 * inch, "Version 0.2  ·  December 2026  ·  github.com/yksanjo/pocketshell")
    c.restoreState()


def inner(c, doc):
    c.saveState()
    c.setFillColor(GREEN)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", 8.5); c.setFillColor(INK)
    c.drawString(M, H - 0.5 * inch, "pocketshell")
    c.setFont("Helvetica", 8.5); c.setFillColor(DIM)
    c.drawRightString(W - M, H - 0.5 * inch, "User Manual")
    c.setStrokeColor(LINE); c.setLineWidth(0.5)
    c.line(M, 0.65 * inch, W - M, 0.65 * inch)
    c.drawCentredString(W / 2, 0.45 * inch, str(doc.page))
    c.restoreState()


doc = BaseDocTemplate(OUT, pagesize=letter, leftMargin=M, rightMargin=M, topMargin=0.85 * inch, bottomMargin=0.85 * inch,
                      title="pocketshell User Manual", author="pocketshell", subject="Connect your phone to your computer's terminal")
frame = Frame(M, 0.85 * inch, W - 2 * M, H - 1.7 * inch, id="f")
doc.addPageTemplates([PageTemplate("cover", [frame], onPage=cover), PageTemplate("inner", [frame], onPage=inner)])

s = [NextPageTemplate("inner"), PageBreak()]
# Content for the pocketshell User Manual. Appended to the shared layout helpers
# (first part of make_guide.py) by make_manual.py.

def mono(t):
    return f"<font face='Courier-Bold'>{t}</font>"


def simple_table(rows, widths, shade_first_col=False, header=False):
    t = Table(rows, colWidths=widths)
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
          ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8)]
    if shade_first_col:
        st.append(("BACKGROUND", (0, 0), (0, -1), SOFT))
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), INK), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(st))
    return t


def bullets(items):
    rows = [[P("•", cell), P(x, cell)] for x in items]
    t = Table(rows, colWidths=[12, W - 2 * M - 12])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


hdr = ParagraphStyle("hdr", parent=cellb, textColor=colors.white)
FULLW = W - 2 * M

# ---------- contents ----------
s += [P("Contents", h1), Spacer(1, 6)]
toc = [("1", "Welcome", "What pocketshell is, what you need, how it works"),
       ("2", "Set up your computer", "Install pocketshell and start it"),
       ("3", "Set up your iPhone", "Scan, turn on Face ID, pair"),
       ("4", "Everyday use", "Open a terminal, the key bar, locking"),
       ("5", "Keeping your computer reachable", "Running the host, restarts, when to pair again"),
       ("6", "Android and the command line", "Termux, one-off commands"),
       ("7", "Troubleshooting", "Status messages, Diagnostics, common fixes"),
       ("8", "Safety, privacy and reference", "Lost phone, security model, commands")]
rows = [[P(f"<font color='{GREEN.hexval()}' size=16><b>{n}</b></font>", cell), P(f"<b>{a}</b><br/><font color='#57606a'>{b}</font>", cell)] for n, a, b in toc]
t = Table(rows, colWidths=[36, FULLW - 36])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
s += [t, Spacer(1, 18),
      callout("<b>Already set up?</b> You never need a new link or code to connect. Open pocketshell on your phone, "
              "unlock with Face ID and tap <b>Open terminal</b>. See chapter 4.")]

# ---------- 1 welcome ----------
s += [PageBreak(), P("1  Welcome", h1),
      P("pocketshell lets you open your computer's command line from your phone, from anywhere, "
        "as if you were sitting in front of it. Restart a service, check a log, or run a quick command "
        "while you're away from your desk.", lead)]
feat = [
    ("Only your phone gets in", "Your computer accepts exactly one paired phone. Every other device is turned away before anything runs, and the attempt is logged."),
    ("Locked with Face ID", "On iPhone, the key that opens your computer is encrypted. Only your face can unlock it."),
    ("No accounts, no passwords", "Devices recognize each other by cryptographic keys. There is no sign-up, cloud login or password to leak."),
    ("Works from anywhere", "Home Wi-Fi, office, or mobile data. No router settings or port forwarding."),
    ("Nothing to install on iPhone", "pocketshell runs in Safari. Add it to your Home Screen and it behaves like an app."),
]
rows = [[P(f"<font color='{GREEN.hexval()}' size=14>●</font>", cell), P(f"<b>{a}</b><br/>{b}", cell)] for a, b in feat]
t = Table(rows, colWidths=[22, FULLW - 22])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
s += [t, Spacer(1, 6), P("What you'll need", h2)]
need = [("A computer", "Mac or Linux, connected to the internet. This is the computer you'll control."),
        ("A phone", "<b>iPhone</b> with iOS 18 or later and Safari, or <b>Android</b> (Chrome, or the Termux app)."),
        ("10 minutes", "Setup happens once. After that, connecting takes a couple of seconds.")]
rows = [[P(f"<b>{a}</b>", cell), P(b, cell)] for a, b in need]
t = Table(rows, colWidths=[1.3 * inch, FULLW - 1.3 * inch])
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                       ("LEFTPADDING", (0, 0), (-1, -1), 10), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
s += [t, Spacer(1, 10), P("How it works", h2)]
flow = Table([[P("<b>Computer</b><br/><font size=8.5 color='#57606a'>runs pocketshell host</font>", ParagraphStyle("c", parent=cell, alignment=TA_CENTER)),
               P("<font color='#58a6ff' size=16>↔</font><br/><font size=8.5 color='#57606a'>encrypted link</font>", ParagraphStyle("c2", parent=cell, alignment=TA_CENTER, fontName="Uni")),
               P("<b>Your phone</b><br/><font size=8.5 color='#57606a'>opens the pocketshell page</font>", ParagraphStyle("c3", parent=cell, alignment=TA_CENTER))]],
             colWidths=[2.0 * inch, 1.6 * inch, 2.0 * inch])
flow.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 1, LINE), ("BOX", (2, 0), (2, 0), 1, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                          ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
s += [flow, Spacer(1, 8),
      P("You pair your phone with your computer <b>once</b>, using a one-time code. From then on they recognize each other "
        "automatically. A relay server helps them find each other across the internet. It only passes along "
        "encrypted data it cannot read.", body)]

# ---------- 2 computer ----------
s += [PageBreak(), P("2  Set up your computer", h1), P("You'll do this once, in the Terminal app.", lead)]
s += [StepHeader(1, "Install pocketshell", "About 5 minutes, mostly waiting"),
      Indent(P("Open <b>Terminal</b> (on a Mac: press <font name='Uni'>⌘</font> Space, type <i>Terminal</i>, press Return). "
               "If you don't have Rust yet, install it and follow the prompts:", body))]
s += codebox(["curl https://sh.rustup.rs -sSf | sh"])
s += [Spacer(1, 6), Indent(P("Close and reopen Terminal, then install pocketshell:", body))]
s += codebox(["cargo install --git https://github.com/yksanjo/pocketshell"],
             "Downloads and builds pocketshell. Run the same command later to update to the newest version.")
s += [Spacer(1, 14), StepHeader(2, "Start pocketshell", "Leave this window open"), Indent(P("Run:", body))]
s += codebox(["caffeinate -i pocketshell host"],
             "caffeinate keeps your Mac from sleeping while pocketshell runs. On Linux, just run: pocketshell host")
s += [Spacer(1, 6), Indent(P("The first time, it shows a <b>QR code</b> for your iPhone, plus a text ticket for Android and other computers:", body)),
      screenbox(["Starting pocketshell host...",
                 "No device paired yet.",
                 "iPhone / browser: scan this QR code with the Camera app, then tap Pair:",
                 "    █▀▀▀▀▀█ ▄▀ █▀▀▀▀▀█     (QR code)",
                 "Android (Termux) / another computer: run",
                 "    pocketshell pair 178f97...a9d9c:2f707e52...@192.168.1.19:51608 --name <nickname>",
                 "This code works once and expires in 10 minutes.",
                 "Waiting for connections. Ctrl-C to stop."]),
      Spacer(1, 8),
      callout("The code works <b>once</b> and expires after <b>10 minutes</b>, or after 5 wrong tries. If that happens, press "
              "Ctrl+C and run the command again for a fresh code.", "note")]

# ---------- 3 iPhone ----------
s += [PageBreak(), P("3  Set up your iPhone", h1), P("Keep the QR code from step 2 on your computer screen.", lead)]
s += [StepHeader(3, "Scan the QR code", "Opens pocketshell in Safari with your pairing code filled in"),
      numbered(["Open the <b>Camera</b> app and point it at the QR code on your computer screen.",
                "Tap the yellow <b>pocketshell</b> link that appears. Safari opens the pocketshell page.",
                "The pairing code travels in the link itself and is never sent to the web server."]),
      Spacer(1, 10),
      StepHeader(4, "Turn on Face ID", "Strongly recommended"),
      numbered(["Tap <b>Set up Face ID</b>.",
                "Safari asks to save a passkey for pocketshell. Tap <b>Continue</b> and look at your phone.",
                "Face ID asks <b>a second time</b>. This is normal: the second scan creates the key that locks pocketshell.",
                "At the bottom you'll see <i>“Protected by Face ID: the key is encrypted…”</i>"]),
      Spacer(1, 10),
      StepHeader(5, "Pair"),
      numbered(["Your code is already in the box. Tap <b>Pair</b>.",
                "Within a few seconds it says <b>Paired</b>. Your computer shows "
                f"{mono('PAIRED new device')} and stops accepting new pairings.",
                "Tap <b>Open terminal</b>. You're in."]),
      Spacer(1, 8),
      callout("<b>Add to Home Screen:</b> in Safari tap <b>Share</b> → <b>Add to Home Screen</b>. pocketshell then opens "
              "full screen, like an app, with one tap."),
      Spacer(1, 6),
      callout("<b>Can't scan?</b> Open " + mono("yksanjo.github.io/pocketshell") + " in Safari, copy the ticket from your computer "
              "(the long text after " + mono("pocketshell pair") + ") and paste it into the box. With the same Apple ID on both "
              "devices, text you copy on the Mac can be pasted on the iPhone.", "note")]

# ---------- 4 everyday ----------
s += [PageBreak(), P("4  Everyday use", h1), P("Once you're paired, connecting takes three taps. No link, no code.", lead)]
three = Table([[P(f"<font color='{GREEN.hexval()}' size=22><b>{n}</b></font><br/><b>{a}</b><br/><font size=9 color='#57606a'>{b}</font>",
                  ParagraphStyle("t3", parent=cell, alignment=TA_CENTER, leading=16)) for n, a, b in
                [("1", "Open pocketshell", "Home Screen icon or Safari"), ("2", "Unlock", "Face ID"), ("3", "Open terminal", "You're on your computer")]]],
              colWidths=[FULLW / 3] * 3)
three.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LINEAFTER", (0, 0), (1, 0), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 12), ("ROUNDEDCORNERS", [8, 8, 8, 8])]))
s += [three, Spacer(1, 6),
      P("Your computer must be running " + mono("pocketshell host") + " (chapter 5).", small),
      P("The key bar", h2),
      P("Phone keyboards are missing keys the command line needs. They sit in a bar above the keyboard:", body)]
keys = [("esc", "Escape. Leaves modes in editors like vim."),
        ("tab", "Completes file and command names."),
        ("ctrl", "Sticky Control: tap ctrl, then a letter. ctrl then C stops a running command."),
        ("← ↑ ↓ →", "Arrow keys. ↑ brings back your previous command."),
        ("^C   ^D", "One-tap Ctrl+C (stop) and Ctrl+D (end input / log out)."),
        ("|  ~  /  -", "Symbols that are hard to find on the iPhone keyboard."),
        ("kbd", "The keyboard button. Brings the keyboard back if it's hidden."),
        ("exit", "Disconnects. Your computer keeps running pocketshell.")]
rows = [[P(k, keyst), P(d, cell)] for k, d in keys]
s += [simple_table(rows, [1.1 * inch, FULLW - 1.1 * inch], shade_first_col=True), Spacer(1, 10), P("Locking", h2),
      P("pocketshell locks itself when you close it, after <b>5 minutes</b> in the background, or when you tap <b>Lock now</b>. "
        "Unlocking always needs Face ID. Rotating the phone resizes the terminal automatically.", body)]

# ---------- 5 reachable ----------
s += [PageBreak(), P("5  Keeping your computer reachable", h1),
      P("Your phone can only connect while your computer is on and running pocketshell.", lead),
      P("Running the host", h2),
      bullets(["Start it in Terminal with " + mono("caffeinate -i pocketshell host") + " and leave that window open. "
               "You can minimize it.",
               "If the Mac sleeps, shuts down or the window is closed, your phone shows <b>Host offline</b>. Start it again "
               "and reconnect. Nothing else is needed.",
               "Restarting is safe. Your computer keeps the same identity (stored in " + mono("~/.pocketshell") + "), "
               "so your phone recognizes it straight away. No new code."]),
      Spacer(1, 6), P("When do I need to pair again?", h2),
      P("Almost never. Pairing is needed only in these cases:", body)]
rows = [[P("<b>Situation</b>", hdr), P("<b>What to do</b>", hdr)]] + [[P(a, cell), P(b, cell)] for a, b in [
    ("New phone", "On the computer run " + mono("pocketshell host --pair") + ", then follow chapter 3 on the new phone."),
    ("You cleared Safari's website data, or tapped <b>Reset this browser</b>", "Same: " + mono("pocketshell host --pair") + ", then pair again."),
    ("You ran " + mono("pocketshell unpair") + " on the computer", "Run " + mono("pocketshell host") + "; it shows a new QR code."),
    ("You moved " + mono("~/.pocketshell") + " or set up a new computer", "The computer has a new identity. Pair again from chapter 3."),
]]
s += [simple_table(rows, [2.6 * inch, FULLW - 2.6 * inch], header=True), Spacer(1, 10),
      callout("Things that do <b>not</b> need pairing again: restarting pocketshell, rebooting the computer, switching Wi-Fi, "
              "using mobile data, updating pocketshell, or closing Safari.")]

# ---------- 6 android / CLI ----------
s += [PageBreak(), P("6  Android and the command line", h1),
      P("pocketshell is one program that runs on both ends. Android phones (with Termux) and other computers can use it directly.", lead),
      P("Android", h2),
      numbered(["The easy way: open " + mono("yksanjo.github.io/pocketshell") + " in Chrome and follow chapter 3.",
                "Or the full command-line version: install <b>Termux</b> from F-Droid, then run " + mono("pkg install rust git") +
                " and " + mono("cargo install --git https://github.com/yksanjo/pocketshell") + "."])]
s += [Spacer(1, 4), P("Pair and connect from a terminal", h2)]
s += codebox(["pocketshell pair <ticket> --name home", "pocketshell connect home"],
             "Use the ticket the computer prints. To disconnect, press Enter, then type ~.")
s += [Spacer(1, 10), P("One-off commands", h2),
      P("Run a single command and get its output and result back, without opening a full session. Put the command in quotes:", body)]
s += codebox(["pocketshell run home -- 'systemctl restart nginx'", "pocketshell run home -- 'tail -n 50 /var/log/syslog'"],
             "The exit code of the command on the computer becomes pocketshell's own exit code, so it works in scripts.")

# ---------- 7 troubleshooting ----------
s += [PageBreak(), P("7  Troubleshooting", h1), P("Status messages", h2),
      P("The dot and word in the top-right corner of the page tell you what pocketshell is doing:", body)]
status = [("reaching relay…", "Connecting to the internet relay. Normally a few seconds."),
          ("online", "Ready. You can pair or open a terminal."),
          ("pairing… / connecting…", "Looking for your computer. Can take up to 30 seconds the first time."),
          ("connected", "You're in a session."),
          ("host offline", "Your computer isn't reachable. See below."),
          ("rejected", "Your computer is paired with a different device.")]
s += [simple_table([[P(a, cellb), P(b, cell)] for a, b in status], [1.8 * inch, FULLW - 1.8 * inch], shade_first_col=True),
      Spacer(1, 10), P("Common problems", h2)]
trouble = [
    ("“Host offline” or “could not reach host”", "Check that " + mono("pocketshell host") + " is running and the computer is awake and online. Try again."),
    ("Stuck on “reaching relay…”", "Your phone's network may block the relay. Try mobile data with Wi-Fi off, or turn off any VPN. If it persists, send the Diagnostics report (below)."),
    ("“Rejected: this browser is not the paired device”", "On the computer run " + mono("pocketshell host --pair") + " and pair again."),
    ("“Pairing code expired” or “pairing locked”", "Restart " + mono("pocketshell host") + " for a fresh code."),
    ("“This host is already paired”", "Only one phone is allowed. To switch phones, run " + mono("pocketshell host --pair") + "."),
    ("Face ID warning: key not encrypted", "Your browser can't use passkey encryption. Use Safari on iOS 18 or later."),
    ("Lost the passkey", "Tap <b>Reset this browser</b> on the lock screen, then pair again."),
]
s += [simple_table([[P(f"<b>{a}</b>", cell), P(b, cell)] for a, b in trouble], [2.2 * inch, FULLW - 2.2 * inch]),
      Spacer(1, 10), P("The Diagnostics report", h2),
      P("If something isn't working, tap <b>Diagnostics</b> at the bottom of the Pair or Home screen, then <b>Copy</b>. "
        "The report shows whether your phone reached the relay, which relay it used, and a technical log of every "
        "connection attempt. Paste it into an email or chat to whoever is helping you. It contains your device's "
        "<i>public</i> key, but nothing secret.", body)]

# ---------- 8 safety + reference ----------
s += [PageBreak(), P("8  Safety, privacy and reference", h1)]
lost = Table([[P("<font color='#cf222e'><b>Lost your phone?</b></font><br/>On your computer, run "
                 + mono("pocketshell unpair") + ". The lost phone is cut off immediately, even if someone has it unlocked. "
                 "Pair your new phone with " + mono("pocketshell host --pair") + ".", cell)]], colWidths=[FULLW])
lost.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ffebe9")), ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#ff8182")),
                          ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                          ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
s += [lost, Spacer(1, 12), P("How pocketshell protects you", h2),
      bullets(["<b>End-to-end encrypted.</b> Everything between your phone and computer is encrypted (QUIC with TLS 1.3), "
               "tied to each device's own key.",
               "<b>One device only.</b> Your computer stores exactly one allowed key. Anyone else is disconnected before a shell starts.",
               "<b>One-time pairing.</b> The code works once, expires after 10 minutes, and locks after 5 wrong tries. "
               "Once paired, pairing closes.",
               "<b>Face ID encryption.</b> On iPhone, your device key is stored only in encrypted form, unlockable by your passkey.",
               "<b>Relays can't read anything.</b> They only forward encrypted packets.",
               "<b>Audit log.</b> Every pairing, session, command and rejected attempt is recorded in " + mono("~/.pocketshell/sessions.log") + ".",
               "<b>Full access.</b> A pocketshell session can do anything your computer account can. Keep Face ID on."]),
      Spacer(1, 10), P("Command reference (on your computer)", h2)]
ref = [("pocketshell host", "Wait for your phone. First time: shows the pairing QR code."),
       ("caffeinate -i pocketshell host", "Same, and keep the Mac awake."),
       ("pocketshell host --pair", "Replace the paired phone with a new one."),
       ("pocketshell unpair", "Cut off the paired phone right away."),
       ("pocketshell whoami", "Show this device's key and its pairings."),
       ("pocketshell host --port 4433", "Use a fixed port, for direct connections on your own network or VPN.")]
s += [simple_table([[P(mono(a), cell), P(b, cell)] for a, b in ref], [2.5 * inch, FULLW - 2.5 * inch], shade_first_col=True),
      Spacer(1, 12),
      P("pocketshell is open source: github.com/yksanjo/pocketshell. Web app: yksanjo.github.io/pocketshell", small)]

doc.build(s)
print("wrote", OUT)
