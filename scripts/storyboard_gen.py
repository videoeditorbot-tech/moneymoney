"""Writes the episode, using only the drawings that exist in assets/."""
import difflib
import glob
import os

from config import ASSETS_DIR, CHANNEL_THEME, EPISODE_TOPIC
from gemini import ask_json
from guard import good_image

SCENES = 10
RULES = 7  # raise this after changing the rules, so a saved old episode is dropped

FIRST_TOPIC = "ماذا لو اختفى المال وعدنا للمقايضة؟"
# one style per episode, in order, so two episodes in a row never feel the same: (name, how to tell it)
FORMATS = [
    ("ماذا لو", "حدث خيالي غريب، مواقف مضحكة بتكبر، وفي الآخر حل ودرس. مثال: ماذا لو الوقت بقى هو العملة؟"),
    ("حكاية بدرس", "قصة ليها بطل ومشكلة وغلطة ونهاية سعيدة. مثال: عمر وأول مصروف"),
    ("رحلة في التاريخ", "الشخصيات ترجع بالزمن وتشوف البداية. مثال: حكاية أول عملة"),
    ("صاحبين وطريقتين", "شخصيتين بيتصرفوا عكس بعض ونشوف النتيجة. مثال: المدخر والمبذر"),
    ("إزاي بيشتغل", "شرح مبسط لحاجة من الحياة اليومية بأمثلة. مثال: رحلة رغيف العيش من القمح للبيت"),
    ("تحدي", "بطل بيعمل تحدي لمدة أسبوع وكل يوم موقف. مثال: أسبوع من غير ما أشتري حاجة ملهاش لازمة"),
    ("أغلاط مشهورة", "عدد من الأغلاط، كل واحدة بموقف مضحك وحلها. مثال: 7 أغلاط وإنت بتتسوق"),
    ("لغز وتشويق", "حاجة اختفت أو موقف محير، ونكتشف السبب خطوة خطوة. مثال: مصروف البيت راح فين؟"),
]

CONTENT_RULES = """قواعد إجبارية: محتوى خفيف مناسب للعيلة. ممنوع تماماً: السياسة والحكومات وقراراتها،
التضخم والغلا والأزمات الاقتصادية، الدولار وأسعار العملات، الضرايب والديون العامة، الأحكام الدينية والفوايد البنكية،
العملات الرقمية، البورصة ونصايح الاستثمار، المراهنات، الحروب، وأي مقارنة بين دول أو طبقات."""

BANNED = ("تضخم", "دولار", "سعر الصرف", "سياس", "الحكومة", "انتخاب", "فتوى", "بيتكوين",
          "العملات الرقمية", "البورصة", "قمار", "مراهن", "الغلاء", "الأزمة الاقتصادية")


def library() -> dict:
    def files(kind):
        return sorted(p for p in glob.glob(os.path.join(ASSETS_DIR, kind, "*"))
                      if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and good_image(p))

    def stem(p):
        return os.path.splitext(os.path.basename(p))[0].lower()

    chars: dict = {}
    for p in files("characters"):
        name, _, pose = stem(p).partition("_")
        chars.setdefault(name, {})[pose or "idle"] = p
    lib = {"characters": chars,
           "backgrounds": {stem(p): p for p in files("backgrounds")},
           "props": {stem(p): p for p in files("props") + files("animals")}}  # animals stand on the ground
    if not lib["characters"] or not lib["backgrounds"]:
        raise RuntimeError("Add at least 1 character and 1 background to assets/ (see assets/README.md)")
    return lib


def make_outline(history: list) -> dict:
    # the first episode is always a "what if"
    style, how = FORMATS[len(history) % len(FORMATS)]
    idea = f"موضوع جديد عن {CHANNEL_THEME} أو مهارات الحياة اليومية، بأسلوب '{style}': {how} (المثال للتوضيح، اختار موضوع مختلف)"
    topic = EPISODE_TOPIC or (idea if history else FIRST_TOPIC)

    def check(d):
        assert_keys = (d["title_ar"], d["description_ar"], d["topic"])
        if len(d["scenes"]) < 8 or not all(assert_keys):
            raise ValueError("outline too short")
        d["scenes"] = [str(s) for s in d["scenes"][:SCENES]]
        everything = " ".join([d["topic"], d["title_ar"], d["description_ar"], *d["scenes"]])
        found = [word for word in BANNED if word in everything]
        if found:
            raise ValueError(f"sensitive topic: {found}")
        d["format"] = style
        return d

    return ask_json(f"""اعمل خطة حلقة يوتيوب كرتون مدتها 13 دقيقة عن: {topic}.
ممنوع تكرار المواضيع دي: {history[-30:]}
{CONTENT_RULES}
أسلوب الحلقة "{style}": {how}
المشهد الأول هو الحدث نفسه من غير تمهيد، والمشهد التاني جوه المغامرة بالفعل. المشهد الأخير ختام قصير.
كل مشهد لازم يبقى موقف مختلف تماماً والأحداث تتصاعد. ممنوع تكرار نفس الفكرة (زي مقايضة ورا مقايضة).
ممنوع تذكر معلومة تاريخية أو أصل كلمة إلا لو مشهورة ومؤكدة.
لو الأسلوب أغلاط أو تحدي أو خطوات: كل مشهد من التاني للتاسع يبقى غلطة أو يوم أو خطوة واحدة.
احكيه كقصة ممتعة أبطالها شخصيات الكرتون، تبدأ بتشويق وتنتهي بدرس بسيط.
ارجع JSON: {{"topic": str, "title_ar": str, "thumb_ar": "عنوان قصير جداً ومشوق للصورة المصغرة من 3 لـ 5 كلمات", "description_ar": str, "tags": [str],
"scenes": [{SCENES} ملخصات قصيرة للمشاهد بالترتيب، الأول تشويق والأخير خاتمة]}}""", check)


def drop_repeats(shots: list, earlier: list) -> list:
    """Remove sentences that are nearly the same as one already said."""
    seen, kept = list(earlier), []
    for shot in shots:
        words = set(shot["text"].split())
        if any(difflib.SequenceMatcher(None, shot["text"], old).ratio() > 0.72
               or len(words & set(old.split())) > 0.7 * len(words | set(old.split())) for old in seen):
            continue
        seen.append(shot["text"])
        kept.append(shot)
    return kept


def proofread(shots: list) -> list:
    """One extra pass for broken or odd words. If it fails, the script is used as it is."""
    lines = [s["text"] for s in shots]

    def check(d):
        fixed = [str(x).strip() for x in d["lines"]]
        if len(fixed) != len(lines) or not all(fixed):
            raise ValueError("proofreading changed the number of lines")
        return fixed

    try:
        fixed = ask_json(f"""راجع السطور دي كمدقق لغوي للعامية المصرية: صلح الكلمات المكسورة أو الغريبة أو اللي ملهاش معنى
والإملاء، وخلي كل جملة طبيعية ومفهومة، من غير ما تغير المعنى أو عدد السطور.
ارجع JSON: {{"lines": [str]}}
{lines}""", check)
    except Exception as exc:
        print(f"Proofreading skipped: {str(exc)[:150]}")
        return proofread(drop_repeats(shots, earlier))
    return [{**shot, "text": text} for shot, text in zip(shots, fixed)]


def write_scene(outline: dict, summary: str, lib: dict, earlier: list | None = None, place: str = "") -> list:
    earlier = earlier or []
    size, enough, extra = "من 170 لـ 190", 150, ""
    if place == "first":
        extra = ("ده أول مشهد: ابدأ بالحدث نفسه من أول جملة (لقطة مشوقة من المغامرة)، من غير تحية ولا تعريف "
                 "ولا تمهيد، ولازم المغامرة الأساسية تبدأ في أول 4 جمل.")
    elif place == "last":
        size, enough = "من 60 لـ 80", 50
        extra = "ده الختام: الحل بسرعة، ودرس في جملة واحدة، ودعوة قصيرة للاشتراك. من غير إعادة أي أحداث."
    chars = {n: sorted(p) for n, p in lib["characters"].items()}

    def check(d):
        shots = []
        for s in d["shots"]:
            text = str(s["text"]).strip()
            if not text:
                continue
            bg = s.get("bg") if s.get("bg") in lib["backgrounds"] else next(iter(lib["backgrounds"]))
            cast = [[c["name"], c.get("pose", "idle")] for c in s.get("chars") or []
                    if c.get("name") in chars][:2]
            prop = s.get("prop") if s.get("prop") in lib["props"] else None
            shots.append({"text": text, "bg": bg, "chars": cast, "prop": prop})
        if not shots:
            raise ValueError("empty scene")
        return {"shots": shots}

    prompt = f"""اكتب مشهد من حلقة "{outline['title_ar']}" بالعامية المصرية على لسان راوي.
المشهد: {summary}
اللي اتقال قبل كده في الحلقة (ممنوع تعيده أو تعيد نفس الموقف بصياغة تانية): {" ".join(earlier[-40:])}
ابني على اللي فات بحدث جديد أكبر أو مفاجأة، ومن غير مواعظ. الأسلوب كوميدي خفيف يناسب العيلة والشباب.
{CONTENT_RULES}
{extra}
المطلوب {size} كلمة، مقسمة لقطات، كل لقطة جملة من 10 لـ 18 كلمة، من غير إيموجي أو إرشادات إخراج.
استخدم الأسماء دي بالظبط:
backgrounds={list(lib['backgrounds'])}
characters(name: poses)={chars}
الشخصيات: omar شاب، baba عم البائع، mona ست، mudir المدير، gedo الجد، teta الجدة، yassin ولد 8 سنين، salma بنت 8 سنين.
نوّع الشخصيات على حسب القصة.
props={list(lib['props'])}
ارجع JSON: {{"shots":[{{"text": str, "bg": str, "chars": [{{"name": str, "pose": str}}], "prop": str|null}}]}}
حد أقصى شخصيتين في اللقطة، والأولى هي اللي بتتحرك شفايفها."""

    def words(items):
        return sum(len(s["text"].split()) for s in items)

    # a short answer is kept and extended, not thrown away
    shots = ask_json(prompt, check)["shots"]
    for _ in range(3):
        if words(shots) >= enough:
            break
        written = " ".join(s["text"] for s in shots)
        shots = drop_repeats(shots, earlier)
        shots += ask_json(f"""{prompt}

الجزء ده اتكتب خلاص: {written}
اكتب تكملة المشهد بس (حوالي {max(20, enough + 20 - words(shots))} كلمة) من غير تكرار.""", check)["shots"]
    return shots
