"""What stands where the records should be, although the site answered 200.

A login form, a refusal, a "not found", a consent or country page reads like any other page
to a program: it has a title, some text and some links. A plan for it would send its reader
to scrape a form. Nothing here is ever answered or clicked: the page is named, and the run
asks for nothing more.

The shape of the page comes first (a password field, links that lead to countries only),
because it needs no language. The wording comes second, in the languages listed below, and
only on a page that is little else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from scrapeplanner.detectors.listing import El, build, outside_chrome
from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import ListingReport, WallName

LITTLE_ELSE = 700
"""Characters outside the menu and the footer: more than this is a page of its own."""
CONSENT_MAX = 3_000
"""Consent pages explain themselves at more length."""
CONSENT_REASON = "the page asks for consent before it shows anything"
FEW_LINKS = 8
"""A page of the site has a menu; a consent page links to its terms and little else."""
BARE = 120
"""Fewer characters than this outside the menu and the footer say nothing."""


@dataclass(frozen=True)
class Wall:
    name: WallName
    reason: str


def _any(*parts: str) -> re.Pattern[str]:
    return re.compile("|".join(parts), re.IGNORECASE)


NOT_FOUND = _any(
    r"\bnot found\b|(?<![\d.,])404(?![\d.,]\d|\d)|(?:page|item|product|job|listing)\b.{0,40}"
    r"(?:doesn.t exist|does not exist|no longer (?:exists|available)|has been removed|is gone)",
    r"nothing (?:was )?found here|can.t (?:find|seem to find) (?:the|that|this) page",
    r"nicht gefunden|existiert nicht|nicht (?:mehr )?(?:verfügbar|vorhanden)",
    r"introuvable|n.existe (?:pas|plus)|non trouvée?|n.est plus disponible",
    r"no (?:se ha )?encontrad[ao]|no existe|ya no está disponible|non trovat[ao]|non esiste",
    r"não (?:foi )?encontrad[ao]|não existe|niet gevonden|bestaat niet",
    r"nie (?:została )?znalezion[aoy]|nie istnieje|не найден|не существует|"
    r"удалена?\b.{0,20}страниц",
    r"غير موجودة?|لم يتم العثور|لا توجد (?:هذه )?الصفحة",
    r"見つかりません|見つかりませんでした|存在しません|找不到|未找到|不存在|"
    r"नहीं मिल|मौजूद नहीं",
)
REFUSAL = _any(
    r"access (?:to this (?:page|site|resource) )?(?:has been |is |was )?(?:denied|blocked|"
    r"restricted)",
    r"(?:you have been|you.ve been|request (?:has been |was )?|"
    r"your ip (?:address )?(?:has been |is )?)"
    r"(?:blocked|banned|rejected)|\b403\b.{0,20}forbidden|unusual (?:traffic|activity)",
    r"(?:automated|robotic) (?:access|requests?|traffic|quer)|"
    r"verify (?:that )?you are (?:a )?human",
    r"(?:zugriff|zugang) (?:wurde )?(?:verweigert|gesperrt|blockiert)|anfrage (?:wurde )?blockiert",
    r"accès (?:a été )?(?:refusé|interdit|bloqué)|acceso (?:ha sido )?(?:denegado|bloqueado|"
    r"restringido)",
    r"accesso (?:negato|bloccato)|acesso (?:negado|bloqueado)|toegang (?:geweigerd|geblokkeerd)",
    r"(?:odmowa|brak) dostępu|dostęp (?:został )?(?:zabroniony|zablokowany)|odmówiono dostępu",
    r"доступ (?:к .{0,40} )?(?:запрещ|закрыт|ограничен|заблокирован)|запрос (?:отклон|"
    r"заблокирован)",
    r"(?:تم )?رفض (?:الوصول|الطلب|طلبك)|الوصول (?:مرفوض|محظور|ممنوع)|تم حظر",
    r"アクセス(?:が|は|を)?(?:拒否|制限|ブロック)|アクセスできません",
    r"(?:访问|訪問|存取)(?:被|已被|遭)?(?:拒绝|拒絕|受限|禁止)|拒绝访问|禁止访问|请求被(?:拒绝|拦截)",
    r"(?:पहुँच|पहुंच|प्रवेश|एक्सेस) (?:अस्वीकृत|अस्वीकार|वर्जित|निषेध|से इनकार)",
)
LOGIN = _any(
    r"(?:please |you (?:must|need to) (?:be )?)?(?:log|sign)(?:ged|ed)?[ -]?in\b|members only",
    r"\b(?:ein|an)loggen\b|melden sie sich an|\banmelden\b|connectez-vous|se connecter|"
    r"s.identifier",
    r"inici(?:e|ar|a) sesión|identifíquese|accedi\b|effettua il login|iniciar sessão|faça login",
    r"\binloggen\b|zaloguj|войдите|войти|авториз|سجّ?ل الدخول|تسجيل الدخول",
    r"ログイン|サインイン|登录|登錄|登入|लॉग ?इन|साइन ?इन",
)
CONSENT = _any(
    r"(?<![a-z])cookies?(?![a-z])|datenschutz|consent|plików cookie|куки|ملفات تعريف|クッキー|कुकी"
)
ACCEPT = _any(
    r"\b(?:accept|agree|allow|consent|got it)|akzeptier|zustimm|einverstanden|accepte|"
    r"acept|accett|aceit|accepteer|akkoord|akceptuj|zgadzam|принять|принимаю|соглас|"
    r"قبول|أوافق|موافق|同意|許可|接受|स्वीकार|सहमत"
)
COUNTRY = _any(
    r"(?:choose|select|pick|change|confirm) (?:your |a )?(?:country|region|location|"
    r"language|store)",
    r"where are you (?:shopping|located)|wählen sie (?:ihr|bitte ihr|eine?) (?:land|region|"
    r"sprache)",
    r"(?:choisissez|sélectionnez) votre (?:pays|région|langue)",
    r"(?:elija|seleccione|elige|selecciona) su? ?(?:país|región|idioma)|tu país",
    r"(?:scegli|seleziona) (?:il tuo )?(?:paese|lingua)|(?:escolha|selecione) (?:o seu |seu )?país",
    r"kies (?:je|uw) land|wybierz (?:swój )?(?:kraj|region|język)|выберите (?:вашу |"
    r"свою )?(?:стран|регион)",
    r"اختر (?:بلدك|دولتك|البلد|الدولة|بلد|منطقتك)|国(?:・地域|や地域|または地域)?を(?:選択|お選び)",
    r"(?:选择|選擇)(?:您的|你的)?(?:国家|國家|地区|地區)|(?:अपना )?देश (?:चुनें|का चयन)",
)
AGE = _any(
    r"(?:are you |you must be |i am )(?:over |at least |of )?(?:the )?(?:legal )?(?:18|19|21|age)",
    r"\b(?:over|under) (?:18|21)\b|\bage (?:verification|check|gate)|\b(?:18|"
    r"21) (?:or older|years)",
    r"(?:mindestens|über) (?:18|21)|volljährig|(?:18|21) ans|majeur|mayor de edad|(?:18|21) años",
    r"maggiorenne|(?:18|21) anni|maior de idade|(?:18|21) anos|(?:18|21) jaar|pełnoletni|"
    r"(?:18|21) lat",
    r"(?:18|21) (?:лет|год)|совершеннолетн|(?:18|21) (?:سنة|عام)|(?:18|20|21)\s?歳|(?:18|"
    r"21)\s?(?:岁|歲)",
    r"(?:18|21) (?:वर्ष|साल)|(?:^|\D)(?:18|21)\s?\+",
)
QUEUE = _any(
    r"waiting room|you are (?:now )?in (?:line|the queue)|queue-it|your (?:estimated )?wait time",
    r"warteschlange|file d.attente|sala de espera|cola virtual|очеред|排队|待合室",
)
_LOGIN_PATH = re.compile(r"/(?:log-?in|sign-?in|users/sign_in|auth|sso|password)(?:/|$)", re.I)
_LOCALE_ROOT = re.compile(r"^/(?:[a-z]{2,3})(?:[-_][a-z]{2,4})?/?$", re.IGNORECASE)
_REFRESH = re.compile(r"^\s*([0-9]{1,6})?\s*[;,]?\s*(?:url\s*=)?\s*['\"]?([^'\"]+)", re.IGNORECASE)


def _moved(doc: HtmlDoc) -> str | None:
    for node in doc.tree.css("meta[http-equiv]"):
        if (node.attributes.get("http-equiv") or "").lower() != "refresh":
            continue
        match = _REFRESH.match(node.attributes.get("content") or "")
        if match and "url" in (node.attributes.get("content") or "").lower():
            target = doc.absolute(match.group(2))
            if int(match.group(1) or 0) <= 10 and target and target != doc.base_url:
                return target
    return None


def _main_text(top: El) -> str:
    parts = [e.own for e in outside_chrome(top) if e.own]
    return " ".join(parts)


def _locales(doc: HtmlDoc, top: El) -> int:
    """Links that lead to a country's or a language's front page, if the page has no other."""
    links = {href for e in outside_chrome(top) for href in e.links}
    paths = [urlsplit(target).path for href in links if (target := doc.absolute(href))]
    local = sum(bool(_LOCALE_ROOT.match(path)) for path in paths)
    return local if local >= 3 and local >= 0.7 * len(paths) else 0


def detect(doc: HtmlDoc, listing: ListingReport, *, records: bool) -> Wall | None:
    """``records``: the page's data (JSON-LD, inline state) holds records."""
    if records or listing.records:
        return None
    if listing.page == "record" and listing.reason != "running text":
        return None
    if listing.main_chars >= CONSENT_MAX:
        return None
    top, order = build(doc.tree.body)
    text = _main_text(top)
    chars = listing.main_chars
    if not top.chars and not top.links:
        return None  # an empty page says so by itself
    buttons = " ".join(e.head for e in order if e.tag in ("button", "a") and e.chars <= 60)
    if listing.page == "record":  # an article, or a consent page that explains itself
        alone = len(top.links) <= FEW_LINKS and any(e.tag == "form" for e in order)
        if chars < CONSENT_MAX and alone and _consent(text, buttons):
            return Wall("consent", CONSENT_REASON)
        return None
    if chars < LITTLE_ELSE and (target := _moved(doc)):
        return Wall("moved", target)
    fields = [e for e in order if e.tag == "input"]
    secret = any((e.attrs.get("type") or "").lower() == "password" for e in fields)
    if chars < 2 * LITTLE_ELSE and secret:
        return Wall("login", "the page is a form that asks for a password")
    path = urlsplit(doc.base_url).path
    if chars < LITTLE_ELSE and fields and _LOGIN_PATH.search(path):
        return Wall("login", f"the address leads to {path}")
    drawn = listing.empty is not None
    said = f"{doc.title or ''} . {text[:600]}"
    if chars < LITTLE_ELSE and not drawn:
        found = _worded(said, text, bool(fields), buttons)
        if found is not None:
            return found
        if count := _locales(doc, top):
            return Wall("country", f"its {count} links lead to countries or languages")
    if chars < CONSENT_MAX and not drawn and _consent(text, buttons):
        return Wall("consent", CONSENT_REASON)
    if drawn and not listing.script_runs:
        return Wall("nothing", f"the list on the page is empty ({listing.empty})")
    if chars < BARE and not listing.script_runs and not drawn and not listing.frame:
        return Wall("nothing", f"{chars} characters of text outside the menu and the footer")
    return None


def _consent(text: str, buttons: str) -> bool:
    return bool(CONSENT.search(text[:900]) and ACCEPT.search(buttons))


def _worded(said: str, text: str, form: bool, buttons: str) -> Wall | None:
    if match := REFUSAL.search(said):
        return Wall("refusal", f'the page says "{_quote(said, match)}"')
    if match := NOT_FOUND.search(said):
        return Wall("not_found", f'the page says "{_quote(said, match)}"')
    if match := QUEUE.search(said):
        return Wall("queue", f'the page says "{_quote(said, match)}"')
    if match := AGE.search(said):
        return Wall("age", f'the page says "{_quote(said, match)}"')
    if match := COUNTRY.search(said):
        return Wall("country", f'the page says "{_quote(said, match)}"')
    if form and (match := LOGIN.search(text)):
        return Wall("login", f'the page says "{_quote(text, match)}"')
    return None


SENTENCE_ENDS = (". ", "! ", "? ", "\u3002", "\u0964")


def _quote(text: str, match: re.Match[str]) -> str:
    """The sentence the words were found in, or the part of a long one that holds them."""
    before = max(text.rfind(mark, 0, match.start()) for mark in SENTENCE_ENDS)
    after = [i for mark in SENTENCE_ENDS if (i := text.find(mark, match.end())) >= 0]
    start = max(before + 1, text.rfind(" ", 0, max(0, match.start() - 15)) + 1)
    end = min(after, default=len(text))
    return text[start : min(end, match.end() + 60)].strip(" .\u3002\u0964")
