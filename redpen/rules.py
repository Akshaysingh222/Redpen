"""Rule engine: project types, decision checklists, vague words and conflicts.

Everything here is deterministic, so the same request always gives the same
review, and it keeps working when no AI key is configured.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

NUM = r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"
DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
FLAGS = re.IGNORECASE


def rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, FLAGS)


# --------------------------------------------------------------------------
# Project types
# --------------------------------------------------------------------------

PROJECT_TYPES: dict[str, dict] = {
    "website": {
        "label": "Website",
        "pattern": rx(r"\b(website|web ?site|site|landing page|web ?page|online store|e-?commerce|wordpress|shopify|web portal)\b"),
        "fields": ["features", "pages", "content_owner", "deadline", "budget", "domain_hosting", "revisions", "done"],
    },
    "app": {
        "label": "App or software",
        "pattern": rx(r"\b(app|apps|application|android|ios|software|crm|saas|dashboard|platform|portal|system)\b"),
        "fields": ["features", "platform", "admin_panel", "integrations", "deadline", "budget", "revisions", "done"],
    },
    "design": {
        "label": "Graphic design",
        "pattern": rx(r"\b(logo|poster|flyer|banner|branding|brand identity|business card|brochure|thumbnail|graphic|menu card|invitation)\b"),
        "fields": ["features", "format_size", "content_owner", "brand_assets", "options_count", "deadline", "budget", "revisions", "done"],
    },
    "video": {
        "label": "Video",
        "pattern": rx(r"\b(videos?|reels?|shorts|youtube|editing|edited|edit|footage|animation|vlog|trailer)\b"),
        "fields": ["features", "video_platform", "video_count", "video_length", "content_owner", "deadline", "budget", "revisions", "done"],
    },
    "content": {
        "label": "Writing or social media",
        "pattern": rx(r"\b(write|writer|writing|articles?|blogs?|copy ?writing|captions?|content|instagram page|social media|posts?)\b"),
        "fields": ["features", "audience", "length", "tone", "seo", "deadline", "budget", "revisions", "done"],
    },
}
PROJECT_TYPES["approval"] = {
    "label": "Client feedback or approval",
    "pattern": rx(r"\b(?:approved?|looks? (?:good|fine)|(?:changes?|design|draft|version|page|layout|logo|video|edit|work|copy|everything|section|result|overall \w+) (?:is|are) (?:fine|correct|okay|ok)|happy with|seems? (?:okay|ok|fine)|go ahead|proceed|move forward|start working|reviewed|checked the|received the|feedback)\b"),
    "fields": ["approved_scope", "changes", "next_step", "deadline", "budget"],
}
GENERAL_FIELDS = ["features", "deadline", "budget", "content_owner", "done"]


# --------------------------------------------------------------------------
# Checklist fields: the decisions a brief needs
# --------------------------------------------------------------------------

@dataclass
class FieldSpec:
    key: str
    label: str
    question: str
    priority: int  # 1 = ask first
    confirm: list[re.Pattern] = field(default_factory=list)
    unclear: list[re.Pattern] = field(default_factory=list)
    unclear_note: str = ""


FIELDS: dict[str, FieldSpec] = {}


def _f(spec: FieldSpec) -> None:
    FIELDS[spec.key] = spec


_f(FieldSpec(
    "features", "Main features", "What must it do? Please list the must-have features.", 1,
))
_f(FieldSpec(
    "pages", "Pages", "How many pages do you need, and which ones?", 1,
    confirm=[rx(rf"\b(?:single|one)[- ]page\b"), rx(rf"\b{NUM}\s+pages?\b")],
    unclear=[rx(rf"\b{NUM}\s*(?:-|to|or)\s*{NUM}\s+pages?\b"), rx(r"\b(?:few|some|multiple|several)\s+pages\b")],
    unclear_note="A range or rough number, not an exact page count.",
))
_f(FieldSpec(
    "deadline", "Deadline", "What is the latest date you can accept for delivery?", 1,
    confirm=[
        rx(r"\b(?:today|tonight|tomorrow)\b"),
        rx(rf"\bthis\s+(?:weekend|week|{DAY})\b"),
        rx(rf"\b(?:by|on|before)\s+(?:{DAY}|\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}|{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?)\b"),
        rx(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}\b"),
        rx(rf"\b(?:in|within)\s+{NUM}\s+(?:days?|weeks?)\b"),
        rx(r"\bbefore\s+(?:christmas|diwali|new year|holi|eid|navratri)\b"),
        rx(r"\bkal tak\b|\baaj (?:hi|tak)\b|\bis (?:hafte|week)\b|\b\d+ din (?:me|mein|main)\b"),
        rx(rf"\b(?:deadline|due)(?: is| date is)?:?\s+(?:{DAY}|today|tomorrow)\b"),
        rx(rf"\b{NUM}\s+(?:days?|weeks?|months?)\s+from\s+(?:today|now)\b"),
        rx(rf"\b(?:in|within)\s+{NUM}\s+months?\b"),
    ],
    unclear=[
        rx(r"\b(?:asap|a\.s\.a\.p|urgent(?:ly)?|as soon as possible|right away|immediately|jaldi|jald se jald|turant)\b"),
        rx(r"\b(?:quickly|quick|fast|soon)\b"),
        rx(rf"\bnext\s+(?:week|month|year)\b"),
        rx(rf"\b(?:by|before|in|till|until)\s+(?:the\s+)?(?:[a-z]+\s+){{0,3}}?{MONTH}\b(?!\s+\d)"),
        rx(r"\bsooner\b|\bno fixed deadline\b"),
    ],
    unclear_note="Not a firm date.",
))
_f(FieldSpec(
    "budget", "Budget", "What budget range do you have in mind?", 2,
    confirm=[
        rx(r"(?:₹|rs\.?|inr|\$|usd|€|£)\s?\d[\d,]*(?:\.\d+)?\s?(?:k|lakhs?|l)?\b"),
        rx(r"\b\d[\d,]*\s?(?:k|lakhs?)?\s?(?:rupees|rs|inr|dollars|usd)\b"),
        rx(r"\b(?:budget(?: is| of)?|(?:will |can )?pay|paying)\s+(?:around |about |upto |up to )?\d[\d,]*(?:\.\d+)?\s?(?:k|lakhs?|thousand)?\b"),
        rx(r"\b(?:within|in) the agreed budget\b|\bagreed (?:budget|price|amount)\b"),
    ],
    unclear=[
        rx(r"\b(?:budget is flexible|flexible budget|best price|lowest price|cheap(?:est)?|affordable|low budget|small budget|reasonable (?:price|rate)|budget[- ]friendly)\b"),
        rx(r"\b(?:how much|price\?|rate\?|package rate|let me know (?:the |your )?(?:price|rate|cost)|what(?:'s| is) (?:your|the) (?:price|rate|cost)|how much will it cost)\b"),
        rx(r"\b(?:sasta|saste me|budget kam(?: hai)?|kam budget|kitna (?:lagega|hoga|charge)|rate kya)\b"),
        rx(r"\b(?:would|will) you charge\b|\byour charges\b|\bpayment(?: details| terms)? (?:will be |to be )?discussed later\b"),
    ],
    unclear_note="The client wants a price but hasn't shared a budget.",
))
_f(FieldSpec(
    "content_owner", "Content provided by", "Who will provide the text, images and other content, and when?", 2,
    confirm=[
        rx(r"\b(?:i|we|my \w+|our \w+)\s*(?:will|'ll|can|shall)\s+(?:send|provide|share|give|supply|write)\b[^.,;!?\n]{0,40}"),
        rx(r"\b(?:text|content|photos?|images?|pictures?|footage|details|copy)\b[^.;!?\n]{0,30}\b(?:i|we)\s*(?:will|'ll)\s+(?:send|provide|share|give)\b"),
        rx(r"\bi have\s+[^.,;!?\n]{0,25}\b(?:videos?|photos?|footage|images?|clips?)\b"),
        rx(r"\b(?:our |the )?(?:content|text|copy|photos) (?:is|are) ready\b|\bwe have (?:all )?(?:the )?(?:content|text|copy|photos)\b"),
        rx(r"\bcan you write\b|\byou (?:will )?write\b"),
        rx(r"\b(?:main|hum|mai)\s+(?:\w+\s+){0,2}bhej\s+(?:dunga|dungi|denge|dege)\b"),
    ],
))
_f(FieldSpec(
    "domain_hosting", "Domain and hosting", "Do you already have a domain name and hosting?", 3,
    confirm=[rx(r"\b(?:already have|we have|i have|own)\s+(?:a\s+|the\s+|our\s+)?(?:domain|hosting|website)\b"), rx(r"\b[\w-]+\.(?:com|in|net|org|co|io|shop)\b"),
             rx(r"\b(?:don't|do not|dont) have (?:a |any )?(?:domain|hosting)(?: yet)?\b")],
    unclear=[rx(r"\b(?:domain|hosting|host it|server)\b")],
))
_f(FieldSpec(
    "platform", "Platform", "Should it run on Android, iPhone, the web, or all of them?", 1,
    confirm=[rx(r"\b(?:android|ios|iphone|both platforms|play ?store|app ?store|web app|pwa|cross[- ]platform|flutter|react native)\b")],
    unclear=[rx(r"\b(?:on mobile|mobile also|work on mobile|mobile|from (?:their |our )?phones?)\b")],
    unclear_note="Mobile could mean a phone-friendly website or an installed app.",
))
_f(FieldSpec(
    "admin_panel", "Admin panel", "Do you need an admin panel to manage users and content?", 2,
    confirm=[rx(r"\badmin(?:\s+(?:panel|dashboard|side))?\b")],
))
_f(FieldSpec(
    "integrations", "Integrations", "Which outside services are needed (payments, SMS, maps, other APIs)?", 2,
    confirm=[rx(r"\b(?:payments?(?: gateway)?|upi|razorpay|stripe|paytm|sms|google maps|maps?|gps|whatsapp|notifications?|api)\b")],
))
_f(FieldSpec(
    "format_size", "Format and size", "Where will it be used, and at what size (print, Instagram post, story, banner)?", 1,
    confirm=[rx(r"\b(?:\d+\s?[x×]\s?\d+|a[2-5]|instagram (?:post|story)|story|square|portrait|landscape|print(?:ed)?|banner size|1080p|4k|pdf|png|svg|jpe?g)\b")],
))
_f(FieldSpec(
    "brand_assets", "Brand assets", "Do you have a logo, brand colours or fonts already?", 2,
    confirm=[rx(r"\b(?:brand colou?rs?|colou?r (?:palette|scheme)|(?:our|existing|current) logo|brand guide(?:lines)?|our fonts?)\b")],
))
_f(FieldSpec(
    "options_count", "Number of options", "How many design options should I send?", 3,
    confirm=[rx(rf"\b{NUM}\s+(?:options|concepts|variations|versions)\b")],
    unclear=[rx(r"\b(?:some|a few|few|multiple)\s+(?:options|concepts|variations|versions)\b"), rx(rf"\b{NUM}\s*(?:-|to|or)\s*{NUM}\s+(?:options|concepts|variations|versions)\b")],
))
_f(FieldSpec(
    "video_platform", "Platform and format", "Where will the videos be posted, and in which format (vertical 9:16 or wide 16:9)?", 1,
    confirm=[rx(r"\b(?:youtube shorts?|shorts|instagram reels?|reels?|tiktok|youtube|9:16|16:9|vertical|horizontal)\b")],
))
_f(FieldSpec(
    "video_count", "Number of videos", "How many finished videos do you need?", 1,
    confirm=[rx(rf"\b{NUM}\s+(?:[a-z]+\s+)?(?:videos?|clips?|reels?|shorts|episodes?)\b")],
))
_f(FieldSpec(
    "video_length", "Video length", "How long should each video be?", 2,
    confirm=[rx(r"\b\d+\s?(?:sec(?:ond)?s?|min(?:ute)?s?)\b")],
))
_f(FieldSpec(
    "audience", "Target audience", "Who is the target audience?", 1,
    confirm=[rx(r"\b(?:for|targeting|aimed at|audience is|write for)\s+(?:[a-z]+\s+){0,2}?(?:students|parents|developers|small businesses|businesses|b2b|b2c|teens|women|men|kids|professionals|customers|beginners|founders|owners|buyers)\b")],
))
_f(FieldSpec(
    "length", "Length and quantity", "How many pieces, and roughly how long should each be?", 1,
    confirm=[rx(r"\b\d+\s?words?\b"), rx(rf"\b{NUM}\s+(?:\w+\s+)?(?:articles?|blogs?|blog posts|posts?|captions?)\b")],
))
_f(FieldSpec(
    "tone", "Tone of voice", "What tone should the writing have: formal, friendly, technical?", 2,
    confirm=[rx(r"\b(?:formal|casual|friendly|technical|playful|conversational|professional) (?:tone|voice|style)\b"), rx(r"\btone\b|\bbrand voice\b")],
))
_f(FieldSpec(
    "seo", "SEO keywords", "Should it include SEO keywords? If yes, which?", 3,
    confirm=[rx(r"\bseo\b|\bkeywords?\b")],
))
_f(FieldSpec(
    "approved_scope", "What is approved", "Which parts exactly are approved, so I can mark them final?", 1,
    confirm=[rx(r"[^.!?\n,;]{0,50}\b(?:looks? (?:good|fine)|(?:is|are) (?:fine|correct)|is included|(?:has |have )?approved|happy with|can (?:proceed|start|move forward)|go ahead|you can start)[^.!?\n,;]{0,40}")],
    unclear=[rx(r"[^.!?\n,;]{0,30}\bseems? (?:okay|ok|fine|good)\b[^.!?\n,;]{0,20}")],
    unclear_note="Sounds positive, but it isn't a clear approval.",
))
_f(FieldSpec(
    "changes", "Changes still needed", "What exactly should change? A short list helps.", 1,
    unclear=[rx(r"[^.!?\n,;]{0,40}\b(?:needs? (?:some |a few )?(?:more )?(?:changes|adjustments|another look|work|fixing)|might need (?:a few )?(?:more )?(?:changes|adjustments)|still needs?)\b[^.!?\n,;]{0,30}"),
             rx(r"\b(?:the )?changes (?:we )?discussed\b")],
    unclear_note="A change is asked for, but not described.",
))
_f(FieldSpec(
    "next_step", "Next step and date", "What happens next, and by when will it be decided?", 2,
    confirm=[rx(rf"\bnext step is\b[^.!?\n]{{0,60}}")],
    unclear=[rx(r"[^.!?\n,;]{0,40}\b(?:discuss(?:ed)?|finali[sz]e|confirm|decide)\b[^.!?\n]{0,40}?\b(?:later|tomorrow|internally|once|after)\b[^.!?\n,;]{0,40}")],
    unclear_note="The decision is postponed, with no date.",
))
_f(FieldSpec(
    "revisions", "Revisions", "How many rounds of changes are included?", 3,
    confirm=[rx(rf"\b(?:{NUM}|unlimited)\s+(?:rounds? of\s+)?(?:revisions?|changes|edits)\b")],
    unclear=[rx(r"\brevisions?\b")],
))
_f(FieldSpec(
    "done", "Definition of done", "How will we both know the work is finished and approved?", 3,
    confirm=[rx(r"\b(?:done when|considered (?:done|complete)|acceptance criteria|sign[- ]off|final approval)\b")],
))


# --------------------------------------------------------------------------
# Explicit deliverables (features)
# --------------------------------------------------------------------------

FEATURES: list[tuple[re.Pattern, str]] = [
    (rx(r"\b(?:contact|enquiry|inquiry) (?:form|page)\b"), "Contact form"),
    (rx(r"\bdonat(?:e|ion|ions)\b"), "Payments"),
    (rx(r"\b(?:booking|appointments?|book (?:a |classes|slots|tables?)|reservations?)\b"), "Booking"),
    (rx(r"\bonline order(?:ing|s)?\b|\border online\b"), "Online ordering"),
    (rx(r"\b(?:upi|razorpay|stripe|paytm)(?:\s+payments?)?\b|\bpayment(?:s| gateway)\b|\bpay (?:online|on the site)\b"), "Payments"),
    (rx(r"\bonline store\b|\be-?commerce\b|\bshopping cart\b|\bcheckout\b"), "Online store"),
    (rx(r"\bgallery\b|\bportfolio\b"), "Gallery"),
    (rx(r"\bblog\b(?! posts?\b)"), "Blog"),
    (rx(r"\blistings?\b"), "Listings"),
    (rx(r"\b(?:log ?in|sign ?up|user accounts?|accounts)\b"), "User accounts"),
    (rx(r"\badmin (?:panel|dashboard)\b"), "Admin panel"),
    (rx(r"\b(?:live )?tracking\b|\btrack (?:delivery|deliveries|orders?|attendance|location)\b"), "Tracking"),
    (rx(r"\bnotifications?\b|\bsms\b"), "Notifications"),
    (rx(r"\bchat ?bot\b|\blive chat\b|\bwhatsapp button\b"), "Chat"),
    (rx(r"\bcaptions?\b|\bsubtitles?\b"), "Captions"),
    (rx(r"\blogo\b"), "Logo"),
    (rx(r"\bposter\b|\bflyer\b"), "Poster"),
    (rx(r"\bredesign\b"), "Redesign"),
    (rx(r"\bfix (?:some |the )?bugs\b|\bbug ?fix(?:es|ing)?\b"), "Bug fixes"),
    (rx(r"\bfinish the (?:app|project|website)\b"), "Finish existing project"),
    (rx(r"\bcrm\b"), "CRM"),
    (rx(r"\blanding page\b"), "Landing page"),
    (rx(rf"\b{NUM}\s+(?:\w+\s+)?articles?\b"), "Articles"),
    (rx(r"\bhandle (?:our |my )?(?:instagram|linkedin|facebook)\b|\bmanage (?:our |my )?(?:instagram|linkedin|facebook|social media)\b"), "Social media management"),
    (rx(r"\b(?:rental|rentals)\b"), "Rentals"),
]


# --------------------------------------------------------------------------
# Vague words: each becomes a concrete question
# --------------------------------------------------------------------------

@dataclass
class Vague:
    pattern: re.Pattern
    label: str
    question: str
    options: list[str]
    priority: int = 2


VAGUE: list[Vague] = [
    Vague(rx(r"\bmodern\b"), "“modern” has no fixed meaning", "What does “modern” mean for this project?",
          ["Clean and minimal", "Bold colours and animation", "Like a site I'll send you"]),
    Vague(rx(r"\bclean\b"), "“clean” has no fixed meaning", "What does “clean” mean to you?",
          ["Lots of white space", "Few colours", "Like a site I'll send you"], 3),
    Vague(rx(r"\baesthetic\b"), "“aesthetic” has no fixed meaning", "Which look do you mean by “aesthetic”? Any examples you like?",
          ["Soft pastel", "Dark and moody", "Earthy and natural"], 3),
    Vague(rx(r"\bminimal(?:ist)?\b"), "“minimalist” has no fixed meaning", "How minimal: wording only, or a simple icon too?",
          ["Wording only", "Simple icon + wording", "Show me both"], 3),
    Vague(rx(r"\bsimple\b|\bbasic\b"), "“simple” doesn't say what's included", "What does “simple” include? Which features are must-haves?",
          ["Just information pages", "Pages + contact form", "I'll list the features"], 1),
    Vague(rx(r"\b(?:premium|luxury|high[- ]end)\b"), "“premium” has no fixed meaning", "What makes it feel premium to you? Any brands you'd compare it to?",
          ["Dark, elegant colours", "Large photos", "Like a brand I'll name"], 3),
    Vague(rx(r"\bprofessional\b(?! tone)"), "“professional” has no fixed meaning", "Which websites or designs feel “professional” to you?",
          ["Corporate and formal", "Clean and friendly", "I'll send examples"], 3),
    Vague(rx(r"\b(?:beautiful|attractive|stunning|eye[- ]catching|catchy|unique|creative|nice)\b"), "Style words with no fixed meaning", "Can you share 2–3 examples of designs you like?",
          ["I'll send links", "Pick for me", "Show me options"], 3),
    Vague(rx(r"\b(?:accha|achha|acha|badhiya|mast|zabardast|ekdum)\b"), "Hinglish praise word, no fixed meaning", "Can you share 2–3 examples you'd call “accha” or “badhiya”?",
          ["I'll send links", "Show me options"], 3),
    Vague(rx(r"\btrendy\b|\bnothing fancy\b|\bfancy\b|\bcalm\b|\bbasic\b"), "Style word with no fixed meaning", "Can you share an example of what you mean?",
          ["I'll send an example", "Show me options"], 3),
    Vague(rx(r"\b(?:changes|things|points|details) (?:we )?discussed\b|\bdiscussed in the last meeting\b|\bas discussed\b"), "Refers to an earlier discussion", "Can you list the points from that discussion, so we both have them in writing?",
          ["I'll send a list", "Let's do a quick call"], 1),
    Vague(rx(r"\b(?:reference|example|sample)s? (?:shared|sent|given) (?:earlier|before)\b"), "Points to an earlier reference", "Which reference exactly, and what should match it: layout, colours or style?",
          ["Layout", "Colours", "Overall style"], 2),
    Vague(rx(r"\bmost of (?:it|the \w+)\b|\bmostly\b"), "Only partly approved", "Which parts are approved, and which still need changes?",
          [], 1),
    Vague(rx(r"\bremaining (?:things|details|assets|work|points|items)\b"), "Open items not listed", "What are the remaining items, and who provides them by when?",
          [], 1),
    Vague(rx(r"\bsame (?:approach|style|way)\b"), "Unspecified approach", "Which parts of the current approach should stay the same?",
          [], 3),
    Vague(rx(r"\badditional features?\b|\bextra (?:features?|work)\b"), "Extra work mentioned", "Which additional features, and are they inside the agreed budget and timeline?",
          [], 1),
    Vague(rx(r"\buser[- ]friendly\b|\beasy to use\b"), "“easy to use” isn't measurable", "Easy to use for whom? Which tasks must be quick?",
          ["First-time users", "Staff who use it daily", "Both"], 2),
    Vague(rx(r"\bviral\b"), "“viral style” has no fixed meaning", "What does “viral style” mean here?",
          ["Fast cuts + trending audio", "Big bold captions", "Like a creator I'll name"], 2),
    Vague(rx(r"\benergetic\b|\bengaging\b"), "“energetic” means different things to different people", "Which pace and mood do you want?",
          ["Fast and upbeat", "Calm and professional", "Somewhere in between"], 2),
    Vague(rx(r"\boutdated\b|\bold\b(?=\s+(?:company\s+)?(?:website|site|design|logo|app))"), "“outdated” doesn't say what to change", "What exactly feels outdated: the design, the content, speed or features?",
          ["Design", "Content", "Features", "All of it"], 1),
    Vague(rx(r"\b(?:like|similar to)\s+(?:zara|uber|amazon|airbnb|swiggy|zomato|apple|netflix|instagram|ola|flipkart|myntra|nike)\b|(?<=like )[A-Z][\w']+(?:\s+[A-Z][\w']+)?|(?<=similar to )[A-Z][\w']+(?:\s+[A-Z][\w']+)?"), "A comparison, not a spec", "Which parts of that do you want: the look, the features, or both?",
          ["Just the look", "Just the features", "Both"], 1),
    Vague(rx(r"\bgood english\b|\bhigh[- ]quality\b"), "Quality with no measure", "How will quality be judged? Any samples you like?",
          ["I'll send samples", "Grammar-checked", "Native-level"], 3),
    Vague(rx(r"\bzero ai content\b|\bno ai\b"), "A rule that needs a check", "How will you check this: an AI detector, or your own review?",
          ["Detector", "Our own review", "Both"], 3),
    Vague(rx(r"\bgrow (?:our |my )?(?:followers|audience|page|engagement)\b"), "Growth with no target", "What growth target and time frame do you have in mind?",
          ["+500 followers/month", "+20% engagement", "Let's discuss"], 2),
    Vague(rx(r"\betc\.?(?=\W|$)|\band so on\b|\band more\b"), "The list isn't finished", "The list ends with “etc.”. What else is included?",
          ["That's everything", "I'll send the full list"], 1),
    Vague(rx(r"\b(?:some|a few)\s+(?:bugs|changes|pages|posts|designs|features|edits)\b"), "Quantity not stated", "How many exactly? Is there a list?",
          ["I'll send a list", "Let's go through it on a call"], 2),
]


# --------------------------------------------------------------------------
# Contradictions
# --------------------------------------------------------------------------

@dataclass
class Conflict:
    a: re.Pattern
    b: re.Pattern
    label: str
    question: str


CONFLICTS: list[Conflict] = [
    Conflict(
        rx(r"\b(?:within|in) the agreed budget\b|\bagreed (?:budget|price)\b|\bsame budget\b"),
        rx(r"\badditional features?\b|\bextra (?:features?|work|time)\b"),
        "Extra work inside the agreed budget",
        "You mentioned extra features or time but the same agreed budget. Are the additions included in that budget, or priced separately?",
    ),
    Conflict(
        rx(r"\b(?:simple|basic|just a|small|minimal)\b"),
        rx(r"\b(?:upi(?: payments?)?|payments?|online store|e-?commerce|checkout|cart|booking|log ?in|sign ?up|accounts|admin panel|dashboard|crm|tracking|like uber|similar to uber|like zara|marketplace)\b"),
        "“Simple” next to complex features",
        "You mentioned a simple project but also features that take real work. Which matters more: launching simple first, or having all the features?",
    ),
    Conflict(
        rx(rf"\b(?:asap|urgent(?:ly)?|today|tonight|tomorrow|quickly|fast|in (?:1|2|3|one|two|three) days?|this weekend|kal tak|jaldi)\b"),
        rx(r"\b(?:online store|e-?commerce|crm|marketplace|like zara|like uber|similar to uber|custom software|app similar)\b"),
        "Tight deadline for a large project",
        "This is a big project for such a short time. Would a smaller first version by your date work, with the rest later?",
    ),
    Conflict(
        rx(r"\b(?:cheap|low budget|small budget|best price|lowest price|affordable|budget[- ]friendly|sasta|budget kam)\b"),
        rx(r"\b(?:premium|luxury|high[- ]end|like zara|like apple)\b"),
        "Low budget with premium expectations",
        "You'd like a premium result at a low price. Which is the priority if we have to choose?",
    ),
    Conflict(
        rx(r"\b(?:send|share|give)\b[^.!?\n]{0,30}\blater\b"),
        rx(r"\b(?:start (?:working|now|right away|immediately)|just start|begin now)\b"),
        "Work should start before the content arrives",
        "Can you send the text and details before I start? Designing without them usually means redoing work.",
    ),
]
