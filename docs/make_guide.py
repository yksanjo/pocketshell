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
    c.drawCentredString(W / 2, 2.4 * inch, "Quick Start Guide")
    c.setFont("Helvetica", 11); c.setFillColor(colors.HexColor("#8b949e"))
    c.drawCentredString(W / 2, 2.1 * inch, "Set up in about 10 minutes  ·  iPhone, Android, Mac and Linux")
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(W / 2, 0.6 * inch, "Version 0.1  ·  github.com/yksanjo/pocketshell")
    c.restoreState()


def inner(c, doc):
    c.saveState()
    c.setFillColor(GREEN)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", 8.5); c.setFillColor(INK)
    c.drawString(M, H - 0.5 * inch, "pocketshell")
    c.setFont("Helvetica", 8.5); c.setFillColor(DIM)
    c.drawRightString(W - M, H - 0.5 * inch, "Quick Start Guide")
    c.setStrokeColor(LINE); c.setLineWidth(0.5)
    c.line(M, 0.65 * inch, W - M, 0.65 * inch)
    c.drawCentredString(W / 2, 0.45 * inch, str(doc.page))
    c.restoreState()


doc = BaseDocTemplate(OUT, pagesize=letter, leftMargin=M, rightMargin=M, topMargin=0.85 * inch, bottomMargin=0.85 * inch,
                      title="pocketshell Quick Start Guide", author="pocketshell", subject="Connect your phone to your computer's terminal")
frame = Frame(M, 0.85 * inch, W - 2 * M, H - 1.7 * inch, id="f")
doc.addPageTemplates([PageTemplate("cover", [frame], onPage=cover), PageTemplate("inner", [frame], onPage=inner)])

s = [NextPageTemplate("inner"), PageBreak()]

# ---------- page 2: welcome ----------
s += [P("Welcome", h1),
      P("pocketshell lets you open your computer's command line from your phone, from anywhere, "
        "as if you were sitting in front of it. Restart a service, check a log, or run a quick command "
        "while you're away from your desk.", lead)]

feat = [
    ("Only your phone gets in", "Your computer accepts exactly one paired phone. Every other device is turned away before anything runs, and the attempt is logged."),
    ("Locked with Face ID", "On iPhone, the key that opens your computer is encrypted and can only be unlocked with your face."),
    ("No accounts, no passwords", "Devices recognize each other by cryptographic keys. There is no sign-up, cloud login or password to leak."),
    ("Works from anywhere", "Home Wi-Fi, office, or mobile data. No router settings or port forwarding needed."),
]
rows = [[P(f"<font color='{GREEN.hexval()}' size=14>●</font>", cell), P(f"<b>{a}</b><br/>{b}", cell)] for a, b in feat]
t = Table(rows, colWidths=[22, W - 2 * M - 22])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
s += [t, Spacer(1, 10), P("What you'll need", h2)]

need = [
    ("A computer", "Mac or Linux, connected to the internet. This is the computer you'll control."),
    ("A phone", "<b>iPhone</b> with iOS 18 or later (uses Safari, nothing to install), or <b>Android</b> (Chrome, or the Termux app)."),
    ("10 minutes", "Setup happens once. After that, opening a session takes a couple of seconds."),
]
rows = [[P(f"<b>{a}</b>", cell), P(b, cell)] for a, b in need]
t = Table(rows, colWidths=[1.3 * inch, W - 2 * M - 1.3 * inch])
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                       ("LEFTPADDING", (0, 0), (-1, -1), 10), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
s += [t, Spacer(1, 14), P("How it works", h2)]

flow = Table([[P("<b>Computer</b><br/><font size=8.5 color='#57606a'>runs pocketshell host</font>", ParagraphStyle("c", parent=cell, alignment=TA_CENTER)),
               P("<font color='#58a6ff' size=16>↔</font><br/><font size=8.5 color='#57606a'>encrypted link</font>", ParagraphStyle("c2", parent=cell, alignment=TA_CENTER, fontName="Uni")),
               P("<b>Your phone</b><br/><font size=8.5 color='#57606a'>opens the pocketshell page</font>", ParagraphStyle("c3", parent=cell, alignment=TA_CENTER))]],
             colWidths=[2.0 * inch, 1.6 * inch, 2.0 * inch])
flow.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 1, LINE), ("BOX", (2, 0), (2, 0), 1, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                          ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
s += [flow, Spacer(1, 8),
      P("You pair your phone with your computer once, using a one-time code. From then on, the two recognize each other "
        "automatically. A relay server helps them find each other across the internet. It only passes along encrypted data "
        "it cannot read.", body)]

# ---------- page 3: computer ----------
s += [PageBreak(), P("Set up your computer", h1), P("You'll do this part once, in the Terminal app.", lead)]

s += [StepHeader(1, "Install pocketshell", "About 3 minutes"),
      Indent(P("Open <b>Terminal</b> (on a Mac: press <font name='Uni'>⌘</font> Space, type <i>Terminal</i>, press Return). "
               "If you don't have Rust yet, install it first and follow the prompts:", body, ), 30)]
s += codebox(["curl https://sh.rustup.rs -sSf | sh"])
s += [Spacer(1, 6), Indent(P("Close and reopen Terminal, then install pocketshell:", body))]
s += codebox(["cargo install --git https://github.com/yksanjo/pocketshell"],
             "This downloads and builds pocketshell. It takes a few minutes the first time.")
s += [Spacer(1, 14)]

s += [StepHeader(2, "Start pocketshell on the computer", "Leave this window open"),
      Indent(P("Run:", body))]
s += codebox(["pocketshell host"])
s += [Spacer(1, 6), Indent(P("The first time, it shows a <b>pairing ticket</b>, a long line of letters and numbers, plus a QR code:", body))]
s += [screenbox(["Starting pocketshell host...",
                 "",
                 "No device paired yet. On your phone run:",
                 "",
                 "    pocketshell pair a1b26d57...3114a88:8ca6776aeede394e@192.168.1.19:4433",
                 "",
                 "This code works once and expires in 10 minutes."]), Spacer(1, 8),
      callout("The ticket works <b>once</b> and expires after <b>10 minutes</b>. If it expires, press Ctrl+C and run "
              "<font face='Courier-Bold'>pocketshell host</font> again for a fresh one.", "note"),
      Spacer(1, 6),
      callout("Keep your computer awake while you're away: start it with "
              "<font face='Courier-Bold'>caffeinate -i pocketshell host</font> on a Mac. If the computer sleeps, your phone can't reach it.")]

# ---------- page 4: phone ----------
s += [PageBreak(), P("Set up your phone", h1), P("Instructions are for iPhone. Android users: the same page works in Chrome.", lead)]

qrt = Table([[QRFlow(URL, 1.45 * inch),
              [P("<b>Scan to open pocketshell</b>", h3),
               P("Point your iPhone camera at this code and tap the link, or type this address into Safari:", cell),
               Spacer(1, 4),
               P(f"<font face='Courier-Bold' size=10>{URL}</font>", cell),
               Spacer(1, 6),
               P("Then tap <b>Share</b> → <b>Add to Home Screen</b> so pocketshell opens full screen like an app.", cell)]]],
            colWidths=[1.75 * inch, W - 2 * M - 1.75 * inch - 30])
qrt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                         ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                         ("LEFTPADDING", (0, 0), (-1, -1), 12), ("ROUNDEDCORNERS", [8, 8, 8, 8])]))
s += [StepHeader(3, "Open pocketshell on your iPhone"), Indent(qrt), Spacer(1, 14)]

s += [StepHeader(4, "Turn on Face ID", "Recommended: protects your computer if your phone is lost"),
      numbered(["Tap <b>Set up Face ID</b>.",
                "Safari asks to save a passkey for pocketshell. Tap <b>Continue</b> and look at your phone.",
                "Face ID asks <b>a second time</b>. This is normal: the second scan creates the key that locks pocketshell.",
                "You'll see <i>“Protected by Face ID”</i> at the bottom of the screen."]),
      Spacer(1, 10)]

s += [StepHeader(5, "Pair your phone with your computer"),
      numbered(["On the computer, select the pairing ticket (the long line after <font face='Courier-Bold'>pocketshell pair</font>) and press <font name='Uni'>⌘</font> C to copy it.",
                "On the iPhone, tap the big box and choose <b>Paste</b>. With the same Apple ID on both devices, "
                "the copied text is shared automatically (Universal Clipboard). You can also AirDrop it, or send it to yourself in Notes.",
                "Tap <b>Pair</b>. When it says <b>Paired</b>, you're done. The computer shows "
                "<font face='Courier-Bold'>PAIRED new device</font> and stops accepting new pairings."]),
      Spacer(1, 6),
      callout("Paste the whole thing. It's fine if it includes <font face='Courier-Bold'>pocketshell pair</font> at the start or "
              "<font face='Courier-Bold'>--name</font> at the end; pocketshell ignores those parts.")]

# ---------- page 5: use ----------
s += [PageBreak(), P("Everyday use", h1), P("Once you're set up, connecting takes three taps.", lead)]

s += [StepHeader(6, "Open a terminal"),
      numbered(["Make sure <font face='Courier-Bold'>pocketshell host</font> is running on your computer.",
                "Open pocketshell on your phone and tap <b>Unlock</b> (Face ID).",
                "Tap <b>Open terminal</b>. You're now typing on your computer. Try <font face='Courier-Bold'>uptime</font> or <font face='Courier-Bold'>ls</font>."]),
      Spacer(1, 10), P("The key bar", h2),
      P("Phone keyboards are missing a few keys that the command line needs. They sit in a bar above the keyboard:", body)]

keys = [("esc", "Escape. Leaves modes in editors like vim."),
        ("tab", "Completes file and command names."),
        ("ctrl", "Sticky Control: tap ctrl, then a letter. ctrl then C stops a running command."),
        ("← ↑ ↓ →", "Arrow keys. ↑ brings back your previous command."),
        ("^C   ^D", "One-tap Ctrl+C (stop) and Ctrl+D (end input / log out)."),
        ("|  ~  /  -", "Symbols that are hard to find on the iPhone keyboard."),
        ("kbd", "The keyboard button. Brings the keyboard back if it's hidden."),
        ("exit", "Disconnects. Your computer keeps running pocketshell.")]
rows = [[P(k, keyst), P(d, cell)] for k, d in keys]
t = Table(rows, colWidths=[1.1 * inch, W - 2 * M - 1.1 * inch])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("BACKGROUND", (0, 0), (0, -1), SOFT), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
s += [t, Spacer(1, 14), P("Locking", h2),
      P("pocketshell locks itself when you close it, after <b>5 minutes</b> in the background, or when you tap <b>Lock now</b>. "
        "Unlocking always needs Face ID.", body)]

s += [Spacer(1, 14), P("Quick reference (on your computer)", h2)]
ref = [("pocketshell host", "Start waiting for your phone"),
       ("pocketshell host --pair", "Replace the paired phone with a new one"),
       ("pocketshell unpair", "Cut off the paired phone right away"),
       ("pocketshell whoami", "Show this computer's key and its pairing")]
rows = [[P(f"<font face='Courier-Bold'>{a}</font>", cell), P(b, cell)] for a, b in ref]
t = Table(rows, colWidths=[2.3 * inch, W - 2 * M - 2.3 * inch])
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))
s += [t]


# ---------- page 6: help ----------
s += [PageBreak(), P("Troubleshooting", h1), Spacer(1, 4)]
trouble = [
    ("“Host offline” or it can't connect", "Check that <font face='Courier-Bold'>pocketshell host</font> is still running and the computer is awake and online. Then try again."),
    ("“Rejected: this browser is not the paired device”", "Your computer is paired with a different phone or browser. On the computer, run <font face='Courier-Bold'>pocketshell host --pair</font> and pair again."),
    ("“Pairing code expired” or “pairing locked”", "Codes last 10 minutes and lock after 5 wrong tries. Restart <font face='Courier-Bold'>pocketshell host</font> for a fresh code."),
    ("“This host is already paired”", "Only one phone is allowed. To switch phones, run <font face='Courier-Bold'>pocketshell host --pair</font>."),
    ("Face ID warning about the key not being encrypted", "Your browser can't use passkey encryption. Use Safari on iOS 18 or later for full protection."),
    ("Lost the passkey, or cleared Safari's website data", "Tap <b>Reset this browser</b> on the lock screen, then pair again with <font face='Courier-Bold'>pocketshell host --pair</font>."),
    ("The terminal looks cut off after rotating", "Wait a second; it resizes automatically. If not, tap <b>exit</b> and open it again."),
]
rows = [[P(f"<b>{a}</b>", cell), P(b, cell)] for a, b in trouble]
t = Table(rows, colWidths=[2.3 * inch, W - 2 * M - 2.3 * inch])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                       ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (0, -1), 0)]))
s += [t, Spacer(1, 16)]

lost = Table([[P("<font color='#cf222e'><b>Lost your phone?</b></font><br/>On your computer, run "
                 "<font face='Courier-Bold'>pocketshell unpair</font>. The lost phone is cut off immediately, "
                 "even if someone has it unlocked. Pair your new phone with <font face='Courier-Bold'>pocketshell host --pair</font>.", cell)]],
             colWidths=[W - 2 * M])
lost.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ffebe9")), ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#ff8182")),
                          ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                          ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
s += [lost, Spacer(1, 16), P("Safety and privacy", h2)]
safety = [
    "Everything between your phone and computer is end-to-end encrypted (QUIC with TLS 1.3).",
    "The relay server that helps your devices find each other cannot read your session.",
    "Your computer keeps a record of every pairing, session, command and rejected attempt in <font face='Courier-Bold'>~/.pocketshell/sessions.log</font>.",
    "Anyone using pocketshell on your phone has the same access you have on your computer. Keep Face ID on.",
    "To stop all access, press Ctrl+C in the window running <font face='Courier-Bold'>pocketshell host</font>.",
]
rows = [[P("•", cell), P(x, cell)] for x in safety]
t = Table(rows, colWidths=[12, W - 2 * M - 12])
t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
s += [t]

doc.build(s)
print("wrote", OUT)
