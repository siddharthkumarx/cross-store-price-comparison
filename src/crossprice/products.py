"""What a shop's product name says: the kind of product, its size, its pack and its shade.

The names in the price lists are Croatian, short and often cut off ("OMEK.RUBLJA 1,5L").
This module reads four things from them and nothing else:

* the kind of product in plain English ("Shampoo"), from a fixed list of rules. Only
  beauty, personal care and household goods have a rule; a name that no rule knows is
  left out and counted, never guessed;
* the amount (millilitres or grams) and the number of pieces, when the name states them;
  a name without an amount is read together with the file's own column for it;
* the numbers that stand for a shade, a sun protection factor or a strength;
* whether the names of one barcode contradict each other in any of these.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from crossprice.pricelists import plain

BEAUTY = "Beauty"
CARE = "Personal care"
HOME = "Household"
GROUPS = (BEAUTY, CARE, HOME)

# Never in this comparison (D-028): food and drink, alcohol, tobacco, medicines and food
# supplements, products for adults, pet food, toys and clothes, and sets, whose content a
# name does not state.
_LEFT_OUT = re.compile(
    r"\b(vino|pivo|rakija|liker|vodka|viski|gin|cigaret\w*|duhan\w*|nikotin\w*|vape|"
    r"sirup|kapi za (nos|oci|uho)|dodatak prehrani|suplement\w*|protein(i|ski|ska|a)|whey|nutella|"
    r"caj|kava|sok|cokolad(a|ica|ice)|keks\w*|bombon\w*|zvak\w*|kasica|hrana|mlijeko zamj|nan|"
    r"pas|pse|psa|mack\w*|mace|poslastic\w*|proslaz\w*|"
    r"prezervativ\w*|kondom\w*|durex|lubrikant|intimni gel|test (trud|na)\w*|"
    r"poklon\w*|set|pokl|gift|kalendar|tester|slikovnic\w*|lego|igrack\w*|lutka|bojank\w*|"
    r"cestitk\w*|vicev\w*|ukrasni|carap\w*|hulahop\w*|gacic\w*|naocal\w*|torbic\w*|neseser|"
    r"majic\w*|bat|baterij\w*|varta|duracell|zarulj\w*|susil\w*|aparat za|ure\W?\s?za|remington|grundig|"
    r"dezinfic\w*|dud[aeu]|dudu|sisac|bocic\w*|scholl|protiv (komar|molj|mrav|zohar|muh)\w*|raid|"
    r"autan|krpelj\w*|lopt[aeu]|biljeznic\w*|gwp|gratis uz|promo set|"
    r"pernic\w*|ruksak\w*|torb[aeu]|knjig\w*|ig(ra|re)|puzzle|figur\w*|fug|svijec\w*|cips|griz|"
    r"whiskas|wanpy|proof|zele\w*|cat|kolac\w*|cookies?|bar|namaz|kreker\w*|vafl\w*|cokolino|kas|zitar\w*|biblij\w*|"
    r"encik\w*|mozak|suprotn\w*|bazen|flaster\w*|hansaplast|fiole|medex|guma za desni|salic[ae]|"
    r"erdal|obuc\w*|cipel\w*|glacal\w*|turban|ogledal\w*|kopc\w*|gumic\w*|clip\w*|invisibobble|"
    # Goods that share a word with ours: a snack and a wand are "štapići" too.
    r"madrac\w*|napuhav\w*|kostim\w*|plast i|tiara|carobni stap\w*|kikirik\w*|slani stap\w*|"
    r"ribl\w*|mesn\w*|vitakraft|kofer\w*|kovceg\w*|epilator\w*|"
    r"klup\w*|prematanje|podlog\w* za premat\w*|hh .*\d{1,3} ?d|\d{2,3} ?den)\b"
)
# Two products in one pack, joined with a plus: "400ML+REGENERATOR 200ML", "EDP 100+DEO150ML",
# "BRIJAČ+GEL 200ML". A plus with more of the same ("250+50ML", "+50 ML GRATIS") is one.
_BUNDLE = re.compile(
    r"\bsamp\w*.*\+ ?(reg|balz)\w*|\b(reg|balz)\w*.*\+ ?samp|"
    r"\d ?(ml|gr?|l|kg|/ ?1|kom) ?\+ ?(?!grat|free|nov)[a-z]{2,}|"
    r"\bed[pt]\d{0,3}\b.*\+ ?[a-z]|"
    r"\b(brij|britv)\w*\W* ?\+ ?(\w+ )?(gel|pjen|dezod)"
)
# The categories of the one chain whose file has them.
_CATEGORIES = frozenset(
    {
        "kozmetika",
        "toaletne potrepstine",
        "sredstva za ciscenje",
        "proizvodi za kucanstvo",
    }
)


@dataclass(frozen=True)
class Kind:
    name: str
    group: str
    # A wide word ("krema") that another shop may say more exactly ("krema za ruke").
    wide: bool = False


def _rule(name: str, group: str, pattern: str, wide: bool = False) -> tuple[Kind, re.Pattern[str]]:
    return Kind(name, group, wide), re.compile(pattern)


# The first rule that matches a name wins: exact words before general ones.
RULES: tuple[tuple[Kind, re.Pattern[str]], ...] = (
    # Hands off the wide words below: these names hold them for another reason.
    _rule(
        "Make-up wipes",
        BEAUTY,
        r"\bmar(am\w*)?\b.*(make ?up|\bmicel|skid\w*.*smin)|(make ?up|\bmicel\w*).*\bmaram",
    ),
    _rule(
        "Make-up brush",
        BEAUTY,
        r"\b(blush|highl\w*|powder|pud\w*|concealer|found\w*|eye ?shadow|eyebrow)\W? ?(brush|kist|cetk)|"
        r"\breal tech\w*.*\b(brush|cetk|kist)|\bbrush (spot|liquid)\b|\bcopic\b|"
        r"\bkist\w*\W? ?(za|z)\W? ?(rumen|pud|sjen|obrv|lic|koz)|"
        r"\bcetk\w*\W? ?(za|z)\W? ?(oci|korekt|rumen|pud|sjen)",
    ),
    _rule(
        "Baby powder", CARE, r"\b(baby|beb|djec|dj|becutan|penaten)\w*\b.*\bpuder|\bpuder\b.*djec"
    ),
    _rule("Body powder", CARE, r"\bpuder za tij|\bmirisni puder|\btalk\b"),
    _rule("Hair styling", CARE, r"\b(puder|powder)\b.*\bstyl"),
    _rule("Sun care", CARE, r"\bmist\b.*\bspf|\bspf\b.*\b(mist|sprej|spray)\b"),
    _rule("Denture care", CARE, r"\bproteza?\w*"),
    _rule("Air freshener", HOME, r"\bmir\w*\W? ?stap\w*"),
    _rule("Baby care", CARE, r"\b(kr|krem\w*|mast)\b.*\bpelen"),
    _rule("Perfume", BEAUTY, r"^(?!.*(\bdeo|\blos|\btus|\bsamp|\bmist\b)).*\bed[pt]\b"),
    _rule("Laundry bleach", HOME, r"\bizbj\w*\W? ?(za )?rub"),
    _rule(
        "Laundry additive",
        HOME,
        r"\bde\w{0,2}z\w{0,2}nf\w*.*\brub|\brub\w*.*\bdezinf|\buk\w*\W? ?(neug\w*\W? ?)?mir\w*.*\brub",
    ),
    _rule("Hair bleach", CARE, r"\bizbj\w*\W? ?(za )?(dlac|kos[ue]\b)|\bcupko\b.*\bizbj"),
    _rule("Toothbrush heads", CARE, r"\bzam\w*\W? ?glav|\bglav\w*\W? ?zamj"),
    _rule("Wet toilet paper", CARE, r"(vlaz\w*|\bvl)\.? ?toal|\btp vl|toal\w*\W? ?pap\w*\W? ?vl"),
    _rule("Stain wipes", HOME, r"vesh to go"),
    _rule(
        "Dry shampoo",
        CARE,
        r"\bsuhi samp|samp\w*\W? ?(za )?suho|\bbatiste\b|\bdry samp|samp\w*.*\b(suho|dry)\b",
    ),
    _rule(
        "Sanitary pads", CARE, r"^\W*(oc )?(always|libresse|naturella|vir 90|discreet)\b|\bdn ul\b"
    ),
    _rule(
        "After-shave",
        CARE,
        r"after ?sh|(po(s|sl|sli|slije|sljije)|nakon)\W* ?(b|br|brij\w*)\b|\blos\w*\W? ?(za )?bri\b|\bpb gill|\blosion\b.*\b(as|pos b)\b",
    ),
    _rule("Colour catcher sheets", HOME, r"(upij|hvat|skuplj)\w*.*\bboj"),
    _rule("Cleaning wipes", HOME, r"(\barf|sanytol|sanitar|pronto|dezinf).*maram|maram\w*.*dezinf"),
    _rule("Washing machine cleaner", HOME, r"\bk2r\b.*\bper|cis\w*.*per\w*\W? ?rub"),
    # Household
    _rule("Washing scent beads", HOME, r"\bperlic\w*"),
    _rule(
        "Fabric softener",
        HOME,
        r"\bomek\w*|\bom (ornel|silan|lenor|violeta|coccolino|softlan)|^\W*(silan|ornel)\b(?!.*(det|kaps|prasak))",
    ),
    _rule("Dishwasher salt", HOME, r"\bsol\b.*(finish|somat|peril)|(finish|somat).*\bsol\b"),
    _rule(
        "Dishwasher rinse aid",
        HOME,
        r"\bsjaj\w*\b.*(finish|somat|peril|posud|\bsud)|(finish|somat).*(\bsjaj|ispir)",
    ),
    _rule("Limescale remover", HOME, r"\bcalgon\b|kamenc\w*|\bkamenac"),
    _rule(
        "Dishwasher care",
        HOME,
        r"cis\w*\W? ?(za )?per\w*\W? ?(su|po)|njeg\w*.*peril\w*.*su|(finish|somat).*(machine|\bdeo|\bcisc|\bnjeg|tek\W? za)|(machine|\bdeo\b).*(finish|somat)",
    ),
    _rule(
        "Dishwasher tablets",
        HOME,
        r"\bjar\b.*\b(tab|kaps)\w*|^\W*(finish|somat)\b|\btab (finish|somat|likvi)|(tab\w*|kaps\w*).*(perilic|strojno|\bsud[ea]|posud)|\blikvi\b.*(tab|kaps|all in one|aio)",
    ),
    _rule(
        "Dish soap",
        HOME,
        r"^\W*(jar|fairy|carli|pur)\b|\b(det|deter\w*|balz\w*|sred\w*|gel)\b.*(\bsud[eaj]?\w*|posud|\bpos\W|ruc\W? ?pr|rucno pr)|\bdet (jar|likvi|pur|carli|cisto)|\blikvi\b",
    ),
    _rule(
        "Stain remover",
        HOME,
        r"\bvanis\w*|(odstr\w*|uklanj\w*|protiv|sred\w*|prasak).*\bmrlj\w* (?!.*(tij|koz|lic))|\bace\b.*mrlj|dr\W? ?beckm?ann?.*mrlj|\bsil\b.*mrlj",
    ),
    _rule(
        "Laundry detergent",
        HOME,
        r"\bdet(?!ox)\w*\b.*(\btek|\bosj|prasak|\bpr\W? ?rub|color|\bblack|\bwhite|\bwl\b)(?!.*(sud|posud|ruc))|\brub(lj\w*|l|\b)|\b(ariel|persil|perwoll|weisser rie\w*|faks|nila|vesh|dash|meri merino)\b|kaps\w* za pr",
    ),
    _rule("Detergent", HOME, r"\bdet(?!ox)\w*\b", wide=True),
    _rule("Toilet cleaner", HOME, r"\bwc\b|\bbref\b|\bdomestos\b|\bharpic\b"),
    _rule("Limescale remover", HOME, r"\bcillit.*\bkam"),
    _rule("Glass cleaner", HOME, r"\bstakl(o|a)\b(?!ker)|\bstaklene\b|window|\bglass clean"),
    _rule("Sponge or cloth", HOME, r"\bspuzv\w*|\bkrp(a|e|u|ica|ice)\b|\bspuz\b|\bmikrofib"),
    _rule(
        "Air freshener",
        HOME,
        r"^\W*osvj?\w*|\bosvj\w*\W? ?(za )?(zr|pro|auto|el)|\bair ?wick\b|\bairw\b|\barw\b|\bglade\b|\bfebreze\b|\bbrise\b|\bambi ?pur\b",
    ),
    _rule(
        "Kitchen roll",
        HOME,
        r"\b(rucnik|rucnici|ruc)\b.*(pap|kuh|sl\b|perfex|olala|violeta|paloma|zewa)|(pap\w*|kuh\w*|papirn\w*)\W? ?(rucn|ruc\b|ubr|rol)|\bubrusi\b",
    ),
    _rule("Toilet paper", HOME, r"toal\w*\W* ?pap|pap\w*\W* ?toal|^\W*tp\b"),
    _rule("Bin bags", HOME, r"(vrec\w*|\bvre\b).*smec|\bvr\w*\W? ?(za )?smec"),
    _rule(
        "Household cleaner",
        HOME,
        r"\bajax\b|\bcif\b|\bmr\W? ?proper|\bsanytol\b|\bsanitar\b|\barf\b|\bcillit|\bpermetal|\bpero\b|\bfrosch\b(?!.*(sapun|tus))|odmasc|\bcis\w*.*(podov|povrs|kuhinj|kupaon|pecni)|za pecnic|univerz\w*\W? ?sred",
    ),
    # Make-up
    _rule("Tweezers", BEAUTY, r"\bpincet\w*|tweezer"),
    _rule("Lash curler", BEAUTY, r"uvij\w*.*trep|curler"),
    _rule("Lash serum", BEAUTY, r"ser\w*.*trep|trep\w*.*ser"),
    _rule("False lashes", BEAUTY, r"umj\w*\W? ?tr|false lashes|ljepil\w*.*(trep|u\W? ?tr)"),
    _rule(
        "Eyebrow product", BEAUTY, r"\bobrv\w*|\bbrows?\b|\beyebr\w*|\bob\b.*olov|olov\w*.*\bob\b"
    ),
    _rule("Mascara", BEAUTY, r"\bmaskar\w*|\bmascara\b|\bmasc\b|(lash|mayb\w*|mny).*\bmaska\b"),
    _rule(
        "Lip liner", BEAUTY, r"olov?\w*.*\busn\w*|lip ?liner|\bol\w*\W? ?(z\W?|za) ?usn|\bpupa ll\b"
    ),
    _rule(
        "Eyeliner",
        BEAUTY,
        r"\beye ?li\w*|\btus (za|u|z)\b.*\bo(c|k)|\bkajal\w*|olov\w*.*\boc(i|iju)\b|\bol\w*\W? ?(z\W?|za) ?oci|\bkohl|^(?!.*(\bgel|njeg|kup|krem|ispir|oral|\bruc|crijev|drzac)).*\btus\b",
    ),
    _rule("Eyeshadow", BEAUTY, r"\bsjenil\w*|eye ?shadow|\bpal\w*\W?.*\boci\b|\bsjen\b"),
    _rule(
        "Lip balm",
        BEAUTY,
        r"balz\w*\W? ?(za |z\W? ?)?usn|lip ?balm|\blabello\b|njeg\w* usn|(krema|melem|maska|mask|maslac) (za )?usn|povec\w* usana|lip (treat|mask|butter|care)|^melem.*(stick|u st)|melem za usn",
    ),
    _rule(
        "Lip gloss",
        BEAUTY,
        r"\bsjajil\w*|\bsjaj\w*\W? ?(za |z\W? ?)?usn|lip ?gloss|\blip oil|ulje za usn|serum za usn|tint za usn|\blg\b|\blip glaze",
    ),
    _rule(
        "Lipstick",
        BEAUTY,
        r"\bruz\b(?!\W? ?(vod|vo?\b|grej|mar|uni|950))|\bruzevi\b|\blipst\w*|\bls\b",
    ),
    _rule("Concealer", BEAUTY, r"\bkorekt\w*|\bconceal(?!.*pud)\w*|kamufl?\w*|prekriv"),
    _rule("Blush", BEAUTY, r"\brumen\w*|\bblush\b(?!.*(ed[pt]|samp))|\bcrvenilo"),
    _rule("Bronzer", BEAUTY, r"\bbron?z(er\w*|ing)?\b|\bcontour\b"),
    _rule("Highlighter", BEAUTY, r"\bhighl\w*|\bhigh\b(?!\W?prot)|\bhajlajt\w*|\bhighligt\w*"),
    _rule(
        "Make-up base",
        BEAUTY,
        r"\bprimer\b|\w*baza za make ?up|podloga za (sm|kap|make)|\bfiks\w*|setting (spr|mist)|\bfixing spr",
    ),
    _rule(
        "Foundation",
        BEAUTY,
        r"\b(t|tek\w*)\W? ?pud|\bfound\w*|\bfdt\b|make ?up|\bpuder tek|\b(bb|cc)\b|\bkremi puder|tonirani serum|puder u kremi",
    ),
    _rule(
        "Face powder", BEAUTY, r"^(?!.*(\bdeo|\bkos|sampon)).*(\bpuder|\bpowd|\bpud\b)", wide=True
    ),
    _rule(
        "Make-up remover",
        BEAUTY,
        r"^(?!.*\bsamp).*\bmice\w*|skid\w*.*(sm|make)|odstr\w*.*sminke|\bmic\W? ?voda",
    ),
    _rule("Nail polish remover", BEAUTY, r"(ods\w*|skid\w*).*(\blaka?\b|nok)|\baceton"),
    _rule(
        "False nails",
        BEAUTY,
        r"umj\w*\W? nok|press.?on|nail tips|ljepil\w* .*nok|\bkiss (nails|nokti|classy|bare)",
    ),
    _rule(
        "Hairspray",
        CARE,
        r"\blak\b.*(\bkos|taft|syoss|wella|3 ?wetter|got2b|nivea)|(taft|syoss|wellaflex|got2b|nivea).*\blak\b",
    ),
    _rule(
        "Nail polish",
        BEAUTY,
        r"\blak\w*\b|nail ?(pol|lac|col)|\bessie\b|\btop coat|\bbase coat|nadlak|podlak|\bpolish\b",
    ),
    _rule("Nail care", BEAUTY, r"\bnok(ti|te|at)\b(?!.*ruk)|\bnail\b|\bmanik|\bturpij", wide=True),
    _rule(
        "Deodorant",
        CARE,
        r"\bdeo\b|\bdeod?\w*\b(?!bad)|\bdezod\w*|\bantipers\w*|\banti ?persp|roll ?-?on",
    ),
    _rule("Self-tanner", CARE, r"samotam\w*|self tan|samot"),
    _rule("Face mist", CARE, r"(vod\w*|maglica|mist|sprej)\b.*\blice\b|cream mist"),
    _rule(
        "Body mist",
        BEAUTY,
        r"\bmist\b(?!.*(tan|lic|hydr))|body spray|(vod\w*|mirisni sprej).*(za|i) ?(tij|kos)|mir\W?\s?za tij",
    ),
    _rule(
        "Perfume",
        BEAUTY,
        r"\bed[pt]\b|\bparf(em|um|umsk\w*|emska)?\b(?!.*0%)|toal\w*\W? ?voda|\bedc\b",
    ),
    _rule("Make-up brush", BEAUTY, r"\bkist\w*\b|\bbrush\b|\bcopic\b"),
    # Hair
    _rule(
        "Hair dye",
        CARE,
        r"\bboj\w*\W? ?(za |z\W? ?)?kos|\bfarba za kos|^\W*(garnier )?(palette|color sens|color nat|olia|koleston|preference|casting|excell|colorsens)|\btinta color|\bboja\b.*(palette|color|loreal|syoss|excell|casting|olia|wella|koleston|smed|plav|crn)|(syoss|garnier|loreal).*(color sens|color nat|olia|casting|excell|prefer)|\bizrast|magic retouch|magic ret\b",
    ),
    _rule("Hair developer", CARE, r"\bhidrogen\b|\bhydrogen\b"),
    _rule(
        "Hairbrush",
        CARE,
        r"\b(cetka|cesalj|cet)\b.*\bkos|tangle teezer|\bcetka\b.*(spiral|parsa)|parsa.*\bcet",
    ),
    _rule("Shampoo", CARE, r"\bsamp\w*|\bsham\w*|\bsam\W?\s?(za )?kos"),
    _rule(
        "Hair conditioner",
        CARE,
        r"^(?!.*(\bkrema|\blic[ea]\b)).*\breg(en\w*|e)?\b|\bbalz\w*\W? ?(za |z\W? ?)?kos|conditioner|(elseve|pantene|fructis|gliss|syoss|schauma|herbal|\bh&s).*\bbalz\w*|\bbalz\w*.*(elseve|pantene|fructis|gliss|syoss|schauma)",
    ),
    _rule(
        "Hair mask",
        CARE,
        r"mask\w*.*\bkos|\bkos\w*.*mask|hair ?mask|hair ?food|(pantene|fructis|elseve|gliss|syoss|schauma|ogx|vitalcare).*\bmask|\bmask\w*.*(pantene|fructis|elseve|gliss|syoss)",
    ),
    _rule(
        "Hair styling",
        CARE,
        r"\bstyling\b|(gel|pjena|vosak|pasta|glina|puder)\b(?!.*(tus|tij)).*\bkos[ue]\b|(taft|got2b).*(gel|pjena|vosak|pasta|sprej)|(gel|pjena|vosak|pasta|sprej).*(taft|got2b)",
    ),
    _rule(
        "Hair care", CARE, r"\bkos[aeu]\b(?!.*(tus|tij))|\bvlasist\w*|\bhair\b(?!.*body)", wide=True
    ),
    # Mouth, shave, hygiene
    _rule(
        "Toothbrush",
        CARE,
        r"cetk\w*.*(zub|colg|oral)|zub\w*.*\bcet|colgate.*\bcet|^\W*cetkica\b|toothbr|zamj\w*\W? ?gla",
    ),
    _rule("Dental floss", CARE, r"\bkonac\b|interdent"),
    _rule(
        "Mouthwash",
        CARE,
        r"(vod\w*|isp\w*|tek\w*|otop\w*).*\bust[ai]\b|mouthw|\blisterine\b|\bcurapro\w*.*\bperio(?!.*past)",
    ),
    _rule("Tooth whitening", CARE, r"izbj\w*.*\bzub|\bzub\w*.*izbj"),
    _rule(
        "Toothpaste",
        CARE,
        r"past\w*\W? ?(za |z\W? ?)?zub|zub\w*\W? ?past|\bz\W? ?(pasta|krema)|\bzp\b|toothp|zubni gel|gel\w* za zub|^\W*(sensodyne|parodontax|colgate|aquafresh|kalodont|elmex|lacalut|signal|blend.a.med)\b",
    ),
    _rule("Denture care", CARE, r"\bproteza?\w*|\bcorega\b|blend.a.dent|\bkukident"),
    _rule(
        "Razor or blades",
        CARE,
        r"\bbrijac\w*|\bpatron\w*|\bbritv\w*|\bzilet\w*|\brazor|\bdopun\w*.*(brij|gill)|^\W*(wilkinson|venus|gillette)(?!.*(gel|pjen|krem|los|deo|balz|stick))",
    ),
    _rule("Shaving product", CARE, r"\bbrij\w*|\bshav\w*"),
    _rule(
        "Hair removal",
        CARE,
        r"\bdep(il)?\w*\W? ?(lic|krem|trak)|depil\w*|\bveet\b|\bcupko\b|\btrake\b.*(vos|lic|noge)|\bepil\w*",
    ),
    _rule(
        "Sanitary pads",
        CARE,
        r"\bulos\w*|\buloz\w* (hig|dnev)|\bul\W? ?hig|\bhig\w*\W? ?ul|\bdn ul|\balways\b|\blibresse\b|\bvir 90\b|\bnaturella\b|\bdiscreet\b",
    ),
    _rule("Tampons", CARE, r"\btampon\w*|\bo\W?b\W? pro"),
    _rule(
        "Wet wipes",
        CARE,
        r"int\w*\W? ?(njeg\w*)?\W? ?maram|maram\w*\W? ?(za )?int|(vlaz\w*|\bvl)\W? ?mar|mar\w*\W? ?vl|wet wipes|\bosvj\w*\W? ?mar",
    ),
    _rule("Nappies", CARE, r"\bpelen(e|a|ice)?\b|\bpampers\b|\bhuggies\b"),
    _rule("Tissues", CARE, r"\bmaram\w*|\bpap\w*\W? ?mar\b|\btissue\b(?!.*mask)", wide=True),
    _rule(
        "Cotton pads or buds",
        CARE,
        r"\bvat[aeu]\b|\bblazinic\w*|\b(us[ie]|hig|vat|pap|bamb|pam|bioraz|kozm|baby|beb|djec).*\bstapic|\bstapic\w*.*\b(us[ie]|hig|vat|pap|bamb|pam|bioraz|kozm|baby|beb|djec)",
    ),
    _rule("Intimate wash", CARE, r"\bintim\w*.*(pran|gel|sapun|los)|(pran|gel|los)\w*.*\bintim"),
    # Skin
    _rule("Soap", CARE, r"\bsapun\w*|\bsap\b|\bsoap"),
    _rule(
        "Sun care",
        CARE,
        r"\bsun\b(?!.*(glow|sculpt|beam|kiss))|\bsunc\w*|\btam\w*\b(?=.*(ulje|krem|ubrz|sun|spr))|ubrz\w*\W? ?tam|after ?sun|\bsunc\W",
    ),
    _rule("Hand cream", CARE, r"\bruk[eu]\b|hand ?cr|hand balm"),
    _rule("Foot care", CARE, r"\bstopal\w*|\bza sto\b|za pete|\bza noge\b|\bfoot"),
    _rule(
        "Bath product",
        CARE,
        r"\bkupk\w*|\b(pjen|sol|kugl)\w* za kup|\bkupelj",
        wide=True,
    ),
    _rule(
        "Shower gel",
        CARE,
        r"\btus\w*\W? ?gel|\bgel\w*\b.*\btu(s\w*|\b)|\btusir\w*|shower|\bkupk\w*|za kup\w*|\bkupelj|\bkrem\w* (za )?tus|\bkup\W|body ?(and|&) ?hair|duschgel|\btij\w*.*\bkos[aeu]\b",
    ),
    _rule("Scrub", CARE, r"\bpiling\w*|\bscrub|\bpeeling"),
    _rule(
        "Eye cream",
        CARE,
        r"\boko ociju|\bokoloc\w*|\bokoo\w*|\beye cr|\bociju\b|za pod\w*\W? ?oko|podocnj",
    ),
    _rule(
        "Face cleanser",
        CARE,
        r"\btonik|\btoner|\bton\W|\bcleans|\bumiv\w*|\bcisc\w*\W? ?(za )?lic|(gel|pjen\w*|mlijek\w*|emulz\w*|kremasti).*\bcis\w*",
    ),
    _rule("Hand cream", CARE, r"^\W*atrix"),
    _rule(
        "Face cream",
        CARE,
        r"\b(krem?\w*|gel|fluid|emul\w*|njeg\w*|cream|creme|kr)\b.*\b(lic\w*|dn\w*|noc\w*|day|night|n/m)\b|\b(dnev\w*|noc\w*|dn)\b.*\b(krem?\w*|njeg\w*|gel|flu\w*|kr)\b|\bvisage\b",
    ),
    _rule("Baby care", CARE, r"\bbaby\b|\bbeb[ae]\b|\bdjec(j|a|u)\w*", wide=True),
    _rule("Face mask", CARE, r"\bmask[aeu]?\b|\bsheet mask", wide=True),
    _rule("Serum", CARE, r"\bserum\w*|\bkoncentrat\w*|\bampul\w*|\bbooster\b|\bser\b", wide=True),
    # A factor alone: a day cream or a serum with one is named by what it is.
    _rule("Sun care", CARE, r"\b(spf|zf) ?\d+", wide=True),
    _rule(
        "Body lotion",
        CARE,
        r"\blosion\w*|\blos\b|\bmlij\w*\W? ?(za )?ti|\bmlijeko\b(?!.*zamj)|\bmaslac\b|(krem\w*|balz\w*|kr)\W? ?(za )?t(ij|i)\w*|body ?(lot|milk|butter|cream)",
        wide=True,
    ),
    _rule("Body oil", CARE, r"(?<!\bbez )\bulj[ea]\w*\b|\boil\b(?!.*(free|rich))", wide=True),
    _rule(
        "Cream",
        CARE,
        r"\bkrem\w*|\bcream|\bcreme|\bmelem\b|\bbalzam\b|\bmast\b|\bkr\b\W? ?(za|lic|tij|prot|od|cin|s)\b",
        wide=True,
    ),
)

# "Not in the middle of a number": no digit, and no digit with a point, right before.
_START = r"(?<!\d)(?<!\d[.,])"
_AMOUNT = re.compile(
    _START + r"(?:(\d{1,2}) ?[x*] ?)?(\d{1,4}(?:[.,]\d{1,3})?)((?: ?\+ ?\d{1,3})*) ?"
    r"(ml|cl|lit|l|kg|gr|g)(?![a-z])(?: ?[x*] ?(\d{1,2})(?![\d.,/]))?"
)
# "1.500 ML": a point for the thousands.
_THOUSANDS = re.compile(r"[1-9]\d?[.,]\d{3}")
_PIECES = re.compile(
    _START
    + r"(\d{1,4})(?:\+(\d{1,2}))? ?(?:/ ?1(?![\d.,])|kom(?:ada)?\b|rol[ae]\b|tab\w*|kaps\w*|kapsula|pcs\b)"
)
_PIECES_TIMES = re.compile(
    _START
    + r"(\d{1,2})(?:\+(\d))? ?[x*] ?(\d{1,3})(?:/ ?1\b)?(?! ?(?:ml|cl|l|kg|gr|g|cm|m)\b)(?![\d.,])"
)
# "SPF50+ 100ML", "35+ 50 ml", "6+ 64/1": a number with a plus and then a space is a sun
# protection factor, an age or a nappy size. It is never added to what follows.
_AT_LEAST = re.compile(r"(?<![\d.,+])(?<!\+ )\d{1,2}\+(?= +\d)")
# "4+1" with no word after it is a count only where blades, brushes or sponges are sold.
_ON_TOP = re.compile(r"(?<![\w,+])(?<!\d\.)(\d{1,2})\+(\d)(?![\d.,/+x])(?! ?(?:ml|cl|l|kg|gr|g)\b)")
_ON_TOP_KINDS = frozenset({"Razor or blades", "Toothbrush", "Toothbrush heads", "Sponge or cloth"})
_DUO = re.compile(r"\bduo ?pack\b")
# The same thing more than once, told in words: "1+1 GRATIS", "3 ZA 2", "DUO PACK".
_MORE_OF_IT = re.compile(r"(?<![\w.,+])(?:(\d)\+(\d) ?(?:grat|free)\w*|(\d) ?za ?\d\b|duo ?pack\b)")
# Paper is told by its sheets: "3X55 l.", "500L".
_SHEETS = re.compile(r"(?:(?<!\d)(\d{1,2}) ?[x*] ?)?(?<![\d.,])\d{2,4} ?l(?:ist\w*)?\b")
_PAPER = frozenset({"Kitchen roll", "Toilet paper", "Wet toilet paper", "Tissues"})
# "4/1" of a hair dye is its tone, "1/1" is one piece.
_TONE = re.compile(r"(?<![\d.,/-])(?!1/1)(\d{1,2})/(\d{1,2})(?![\d/])")
# "5.3 G" is golden and "9L" is light: letters of a tone, no grams and no litres.
_TONE_LETTER = re.compile(r"(?<![\d.,])(\d{1,2}[.,]\d{1,2} ?(?=g\b)|\d{1,2} ?(?=l\b))[gl]\b")
_LIGHT_OR_DARK = (
    ("light", re.compile(r"\b(?:sv|svj|svij|svi?jetl\w*|svijtl\w*|light|lt)\b")),
    ("medium", re.compile(r"\b(?:sred\w*|sr|medium|med|mid)\b")),
    ("dark", re.compile(r"\b(?:tamn\w*|dark|dk|deep)\b")),
)
# "3u1", "2in1", "3 U 1": what it does, not how many and not which shade.
_IN_ONE = re.compile(r"(?<!\d)\d{1,2} ?(?:u|in) ?1\b")
_WASHES = re.compile(_START + r"(\d{1,3}) ?(?:wl|pr(?:anja)?)\b")
_SPF = re.compile(r"\b(?:spf|zf|sf|f|faktor) ?(\d{2})\b\+?|\b(?:spf|zf|sf|faktor) ?(\d)\b\+?")
_PERCENT = re.compile(_START + r"(\d{1,2}(?:[.,]\d)?) ?%")
# Eau de parfum, de toilette and de cologne: three products of one name.
_SCENT = (
    ("edp", re.compile(r"\bedp\b|parfemska voda|\bvod\w* parf")),
    ("edt", re.compile(r"\bedt\b|toaletna voda|\btoal\w*\W? ?voda")),
    ("edc", re.compile(r"\bedc\b|kolonjska")),
)
_NUMBER = re.compile(r"\d+")
# A shop's own article number at the end of a name: "0057", "44020".
_CODE = re.compile(r"0\d{3}|\d{5,}")
# Ages and weights of children ("2-6 g.", "4-9kg") are no amounts.
_RANGE = re.compile(r"\d+ ?[-+] ?\d+ ?(?:kg|g|god|mj|m)\b(?!\w)")
# A shade as the shop writes it; "24h", "3u1", "2in1" and "2000 cal" are no shades.
_SHADE = re.compile(
    r"(?<![\d.,-])(\d{1,4}(?:[.,-]\d{1,3})?)(?!\d)(?! ?(?:h\b|u ?\d|in ?\d|cal|x\b|%))"
)
# Litres and kilos are the size of a detergent, not of a lipstick or a hair dye ("9L").
_BIG = 3000
_UNIT = {"ml": ("ml", 1), "cl": ("ml", 10), "l": ("ml", 1000), "lit": ("ml", 1000)} | {
    "lt": ("ml", 1000),
    "g": ("g", 1),
    "gr": ("g", 1),
    "kg": ("g", 1000),
}
AMOUNT_TOLERANCE = 0.03
# Grams and millilitres of one thing are near each other: a foam weighs least.
_G_TO_ML = 2.5
_NET = re.compile(r"(\d+(?:[.,]\d+)?) ?(ml|cl|lt|lit|l|kg|gr|g)")
# A net content column is used when it agrees with this share of its own file's names.
NET_AGREES = 0.9
# Kinds sold by the piece: "4X80" is 320 of them.
_COUNTED = frozenset(
    {
        "Wet toilet paper", "Stain wipes", "Sanitary pads", "Colour catcher sheets", "Cleaning wipes",
        "Washing scent beads", "Dishwasher tablets", "Laundry detergent", "Kitchen roll", "Toilet paper",
        "Bin bags", "Make-up wipes", "Hair removal", "Tampons", "Wet wipes", "Nappies", "Tissues",
        "Cotton pads or buds",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Said:
    """What one name states. Empty sets mean that it says nothing about it."""

    kind: Kind | None = None
    # Unit -> total amounts (a pack of 2 x 75 ml states 150).
    amounts: dict[str, frozenset[float]] = field(default_factory=dict)
    amount_text: str = ""
    # The file's own net content, as (unit, least, most), when the name states none.
    net: tuple[str, float, float] | None = None
    pieces: frozenset[int] = frozenset()
    more_of_it: bool = False  # "1+1 GRATIS": more than one of what the amount says
    washes: frozenset[int] = frozenset()
    spf: frozenset[int] = frozenset()
    percent: frozenset[str] = frozenset()
    scent: frozenset[str] = frozenset()
    numbers: frozenset[int] = frozenset()
    shades: tuple[str, ...] = ()
    tones: frozenset[str] = frozenset()


def tidy(name: str) -> str:
    """The name as the rules read it: a broken letter of a shop's export mended first."""
    mended = name.replace("\x00", " ").replace("\u00b4", "z").replace("\u00a6", "s")
    return plain(re.sub(r"(?<=\d)_(?=\d)", "-", mended))


def kind(name: str) -> Kind | None:
    """The kind of product that one name states, or ``None``."""
    text = tidy(name)
    for found, rule in RULES:
        if rule.search(text):
            return found
    return None


def left_out(names: Iterable[str], categories: Iterable[str] = ()) -> bool:
    """Not in scope: a word of the list above, or a shop's own category says so."""
    if any(plain(c) not in _CATEGORIES for c in categories):
        return True
    texts = [tidy(n) for n in names]
    return any(_LEFT_OUT.search(x) or _BUNDLE.search(x) for x in texts)


def outside_brands(rows: Iterable[tuple[str, str]]) -> frozenset[str]:
    """Brands that the chain with categories sells mostly outside our groups (food, toys),
    from its (brand, category) pairs: another chain's product of such a brand is left out
    when the chain with categories does not list it itself."""
    count: dict[str, list[int]] = {}
    for brand, category in rows:
        seen = count.setdefault(plain(brand), [0, 0])
        seen[0] += 1
        seen[1] += plain(category) in _CATEGORIES
    return frozenset(b for b, (n, ours) in count.items() if b and n >= 5 and ours * 2 < n)


def _value(raw: str) -> float:
    return float(raw.replace(",", "."))


def _amount_text(times: int, value: float, unit: str) -> str:
    base, factor = _UNIT[unit]
    total = value * factor
    big = "l" if base == "ml" else "kg"
    shown = f"{total / 1000:g} {big}" if total >= 1000 else f"{total:g} {base}"
    return f"{times} x {shown}" if times > 1 else shown


def _cleared(name: str) -> tuple[str, set[int]]:
    """(the name without ages, factors and "3u1", the sun protection factors in it)."""
    text = _RANGE.sub(" ", tidy(name))
    spf = {int(a or b) for a, b in _SPF.findall(text)}
    return _IN_ONE.sub(" ", _AT_LEAST.sub(" ", _SPF.sub(" ", text))), spf


def _amounts(text: str) -> tuple[dict[str, frozenset[float]], str]:
    """(unit -> total amounts, the first of them as the page writes it)."""
    amounts: dict[str, set[float]] = {}
    shown = ""
    for times_raw, value_raw, more_raw, unit, after_raw in _AMOUNT.findall(text):
        times = int(times_raw or after_raw or 1)
        if unit in ("ml", "g", "gr") and _THOUSANDS.fullmatch(value_raw):
            value_raw = re.sub(r"[.,]", "", value_raw)
        value = _value(value_raw) + sum(int(x) for x in _NUMBER.findall(more_raw))
        if not value or not times:
            continue
        base, factor = _UNIT[unit]
        amounts.setdefault(base, set()).add(round(times * value * factor, 2))
        shown = shown or _amount_text(times, value, unit)
    return {u: frozenset(v) for u, v in amounts.items()}, shown


def _net(net: str) -> tuple[str, float, float] | None:
    """The column's "50 ml" or "0,08 l" with what its last digit leaves open."""
    m = _NET.fullmatch(plain(net))
    if not m or not _value(m[1]):
        return None
    base, factor = _UNIT[m[2]]
    half = 0.5 * 10 ** -len(m[1].replace(",", ".").partition(".")[2])
    value = _value(m[1])
    return base, max(value - half, 0) * factor, (value + half) * factor


def _pieces(text: str, found: str) -> tuple[set[int], str]:
    """(the numbers of pieces in a name, the text without them)."""
    pieces: set[int] = set()
    for a, more, b in _PIECES_TIMES.findall(text):
        times, each = int(a) + int(more or 0), int(b)
        # "2X750" of a gel: two bottles, and a size whose unit is not written.
        pieces.add(times * each if found in _COUNTED or each <= 20 else times)
    text = _PIECES_TIMES.sub(" ", text)
    for a, more in _PIECES.findall(text):
        # "4+56KOM" of nappies is size 4+, "6+2KOM" of blades is eight.
        pieces.add(int(more) if more and found == "Nappies" else int(a) + int(more or 0))
    text = _PIECES.sub(" ", text)
    if found in _ON_TOP_KINDS:
        if not pieces:
            pieces |= {int(a) + int(b) for a, b in _ON_TOP.findall(text)}
            if not pieces and _DUO.search(text):
                pieces.add(2)
        text = _ON_TOP.sub(" ", text)
    return {p for p in pieces if p > 1}, text


def read(name: str, net: str = "") -> Said:
    """Everything this module reads from one name. ``net`` is the net content that the
    file states in a column of its own; it counts only where the name states none."""
    found = kind(name)
    text, spf = _cleared(name)
    if found and found.name in _PAPER:
        text = _SHEETS.sub(lambda m: f"{m[1]}/1 " if m[1] else " ", text)
    if found and found.name == "Hair dye":
        text = _TONE.sub(r"\1.\2", _TONE_LETTER.sub(r"\1 ", text))
    amounts, amount_text = _amounts(text)
    rest = _AMOUNT.sub(" ", text)
    more = _MORE_OF_IT.search(rest)
    if more and re.search(r"(?<!\d)\d{1,2} ?[x*] ?\d", text):
        more = None  # "DUOPACK 2X50G" says how many already
    if more:
        times = int(more[1] or 0) + int(more[2] or 0) or int(more[3] or 2)
        # "400ML DUO PACK" can mean each bottle or both: either total may be right.
        amounts = {u: v | {round(x * times, 2) for x in v} for u, v in amounts.items()}
        if not (found and found.name in _ON_TOP_KINDS):
            rest = _MORE_OF_IT.sub(" ", rest)
    percent = {x.replace(",", ".") for x in _PERCENT.findall(rest)}
    rest = _PERCENT.sub(" ", rest)
    washes = {int(x) for x in _WASHES.findall(rest)}
    rest = _WASHES.sub(" ", rest)
    pieces, rest = _pieces(rest, found.name if found else "")
    return Said(
        kind=found,
        amounts=amounts,
        amount_text=amount_text,
        net=_net(net) if not amounts else None,
        pieces=frozenset(pieces),
        more_of_it=bool(more),
        washes=frozenset(washes),
        spf=frozenset(spf),
        percent=frozenset(percent),
        scent=frozenset(key for key, rule in _SCENT if rule.search(text)),
        numbers=frozenset(int(n) for n in _NUMBER.findall(rest) if not _CODE.fullmatch(n)),
        shades=tuple(_shade(x) for x in _SHADE.findall(rest)),
        tones=frozenset(key for key, rule in _LIGHT_OR_DARK if rule.search(text)),
    )


def net_agrees(rows: Iterable[tuple[str, str]]) -> bool:
    """Whether a file's net content column says what its own names say, from its
    (name, column) pairs. A column that holds the weight with the packaging does not."""
    both = same = 0
    for name, net in rows:
        column = _net(net)
        amounts = _amounts(_cleared(name)[0])[0] if column else {}
        if column and column[0] in amounts:
            both += 1
            same += any(_inside(x, column) for x in amounts[column[0]])
    return same >= NET_AGREES * both


def _shade(raw: str) -> str:
    """ "030" and "30" are one shade, "7,31" and "7.31" too, "8.0" is 8."""
    main, _, part = re.sub(r"[,-]", ".", raw).partition(".")
    main = main.lstrip("0") or "0"
    return f"{main}.{part}" if part.strip("0") else main


def _apart(sets: Sequence[frozenset[int]] | Sequence[frozenset[str]]) -> bool:
    """Two names state something and share none of it."""
    stated = [s for s in sets if s]
    return any(not (a & b) for i, a in enumerate(stated) for b in stated[i + 1 :])


def _close(x: float, y: float) -> bool:
    return abs(x - y) <= AMOUNT_TOLERANCE * max(x, y)


def _inside(x: float, net: tuple[str, float, float]) -> bool:
    return net[1] * (1 - AMOUNT_TOLERANCE) <= x <= net[2] * (1 + AMOUNT_TOLERANCE)


def _numbers_apart(sets: Sequence[frozenset[int]]) -> bool:
    """Two names share no number, or each has one that the other has not: "24H 10" and
    "24H 20" share the hours and differ in the shade."""
    stated = [s for s in sets if s]
    return any((a - b) and (b - a) for i, a in enumerate(stated) for b in stated[i + 1 :])


def _names_differ(a: Said, b: Said) -> bool:
    """Both names state an amount and it is not the same one."""
    shared = a.amounts.keys() & b.amounts.keys()
    for unit in shared:
        if not any(_close(x, y) for x in a.amounts[unit] for y in b.amounts[unit]):
            return True
    if shared or not a.amounts or not b.amounts:
        return False
    one, other = (max(max(v) for v in said.amounts.values()) for said in (a, b))
    return max(one, other) > _G_TO_ML * min(one, other)


def _column_differs(a: Said, b: Said) -> bool:
    """The size column beside a name without an amount speaks against the other one."""
    for one, other in ((a, b), (b, a)):
        stated = other.amounts.get(one.net[0]) if one.net else None
        if one.net and stated and not any(_inside(x, one.net) for x in stated):
            return True
    if a.net and b.net and a.net[0] == b.net[0]:
        low, high = max(a.net[1], b.net[1]), min(a.net[2], b.net[2])
        return low > high and not _close(low, high)
    return False


def _any_pair(said: Sequence[Said], differ: Callable[[Said, Said], bool]) -> bool:
    return any(differ(a, b) for i, a in enumerate(said) for b in said[i + 1 :])


def _amounts_apart(said: Sequence[Said], found: Kind) -> bool:
    if _any_pair(said, _names_differ):
        return True
    # For make-up one chain's names state the weight with the packaging: there a column takes
    # the size out of the title, and not the product out of the comparison.
    return found.name not in _SHADED and _any_pair(said, _column_differs)


def _once_and_more(a: Said, b: Said) -> bool:
    """One name says "1+1 GRATIS" and the other the same amount without a word of it."""
    one, more = (a, b) if b.more_of_it else (b, a)
    if not more.more_of_it or one.more_of_it or one.pieces:
        return False
    return any(
        min(more.amounts[u]) in one.amounts[u] for u in more.amounts.keys() & one.amounts.keys()
    )


def one_kind(said: Sequence[Said]) -> tuple[Kind | None, bool]:
    """(the kind the names agree on, whether they contradict each other). A wide word
    gives way to an exact one; two exact ones that differ are a contradiction. A wide
    word alone ("cream") counts only with an amount: without one it says too little."""
    stated = [s.kind for s in said if s.kind]
    if not stated:
        return None, False
    exact = {k.name: k for k in stated if not k.wide}
    if len(exact) > 1:
        return None, True
    if exact:
        return next(iter(exact.values())), False
    if not any(s.amounts or s.pieces for s in said) and stated[0].name != "Face powder":
        return None, False
    order = {k.name: i for i, (k, _) in enumerate(RULES)}
    return min(stated, key=lambda k: order[k.name]), False


# Kinds whose number is the shade: two shops that give another number sell another shade.
_SHADED = frozenset(
    {
        "Eyebrow product", "Mascara", "Lip liner", "Eyeliner", "Eyeshadow", "Lip balm", "Lip gloss",
        "Lipstick", "Concealer", "Blush", "Bronzer", "Highlighter", "Make-up base", "Foundation",
        "Face powder", "Nail polish", "Hair dye", "False lashes", "False nails",
    }
)  # fmt: skip


_ON_THE_FACE = frozenset({"Foundation", "Concealer", "Face powder", "Make-up base", "Blush"})


def contradiction(said: Sequence[Said], found: Kind) -> str:
    """Why these names of one barcode are not the same product, or ""."""
    if _amounts_apart(said, found):
        return "size"
    # The size of a nappy is a number from 1 to 8.
    if found.name == "Nappies" and _apart([frozenset(n for n in s.numbers if n < 9) for s in said]):
        return "size"
    if (
        _apart([s.pieces for s in said])
        or _apart([s.washes for s in said])
        or _any_pair(said, _once_and_more)
    ):
        return "pack"
    if (
        _apart([s.spf for s in said])
        or _apart([s.percent for s in said])
        or _apart([s.scent for s in said])
    ):
        return "strength"
    if found.name in _SHADED and (
        _numbers_apart([s.numbers for s in said]) or _apart([s.tones for s in said])
    ):
        return "shade"
    return ""


def same_thing(before: str, now: str) -> bool:
    """Whether one chain's name for a barcode still tells of the same product a day
    later. A barcode can be used again for another size, shade or product."""
    said = [read(before), read(now)]
    found, apart = one_kind(said)
    return not apart and not (found and contradiction(said, found))


def shown_name(said: Sequence[Said], found: Kind) -> str:
    """The product as the page shows it: its kind, amount, pack and shade, no brand."""
    parts = [found.name]
    if found.name != "Hair dye":
        parts += _common_amount(said, found)
    counts = [s.pieces for s in said if s.pieces]
    # "5/1" in one name of a foundation means five in one, not five of them.
    one_in_all = found.name in _ON_THE_FACE and len(counts) < len(said)
    if counts and not one_in_all and found.name != "Hair dye":  # "4/1" is a tone
        both = frozenset.intersection(*counts)
        if both and " x " not in "".join(parts):  # "3 x 2 g" says the pieces already
            parts.append(f"{max(both)} pieces")
    if found.name in _SHADED:
        shade = _common_shade(said)
        if shade:
            parts.append(f"shade {shade}")
    return ", ".join(parts)


def _common_amount(said: Sequence[Said], found: Kind) -> list[str]:
    """The amount that most names state, or none when a size column speaks against it."""
    stated = [
        s
        for s in said
        if s.amount_text
        and _plausible(s, found)
        and not (found.name in _SHADED and any(_column_differs(s, t) for t in said))
    ]
    agree = [sum(not _names_differ(s, t) for t in stated if t.amounts) for s in stated]
    return [stated[agree.index(max(agree))].amount_text] if stated else []


def _plausible(said: Said, found: Kind) -> bool:
    if found.group == HOME:
        return True
    return all(x <= _BIG for amounts in said.amounts.values() for x in amounts)


def _common_shade(said: Sequence[Said]) -> str:
    """The last number that every name with a number states: shops put the shade last."""
    lists = [s.shades for s in said if s.shades]
    if len(lists) < 2:
        return ""
    common = [x for x in lists[0] if all(x in other for other in lists[1:])]
    return common[-1] if common else ""
