"""Choose sign text from mapped names and country-specific category labels."""

import unicodedata


_CATEGORIES = (
    "bakery", "pharmacy", "bar", "pub", "cafe", "restaurant", "fast_food",
    "supermarket", "convenience", "shop", "townhall", "police", "hospital",
)

# Storefronts use short, conventional headings. The labels in each row follow _CATEGORIES.
TRANSLATIONS = {
    language: dict(zip(_CATEGORIES, labels.split("|"), strict=True))
    for language, labels in {
        "en": "Bakery|Pharmacy|Bar|Pub|Café|Restaurant|Fast Food|Supermarket|Convenience Store|Shop|Town Hall|Police|Hospital",
        "fr": "Boulangerie|Pharmacie|Bar|Pub|Café|Restaurant|Restauration rapide|Supermarché|Épicerie|Boutique|Mairie|Police|Hôpital",
        "de": "Bäckerei|Apotheke|Bar|Kneipe|Café|Restaurant|Imbiss|Supermarkt|Lebensmittelgeschäft|Geschäft|Rathaus|Polizei|Krankenhaus",
        "it": "Panetteria|Farmacia|Bar|Pub|Caffè|Ristorante|Fast food|Supermercato|Alimentari|Negozio|Municipio|Polizia|Ospedale",
        "es": "Panadería|Farmacia|Bar|Pub|Cafetería|Restaurante|Comida rápida|Supermercado|Tienda de conveniencia|Tienda|Ayuntamiento|Policía|Hospital",
        "pt": "Padaria|Farmácia|Bar|Pub|Café|Restaurante|Comida rápida|Supermercado|Minimercado|Loja|Câmara Municipal|Polícia|Hospital",
        "pt-br": "Padaria|Farmácia|Bar|Pub|Café|Restaurante|Comida rápida|Supermercado|Loja de conveniência|Loja|Prefeitura|Polícia|Hospital",
        "nl": "Bakkerij|Apotheek|Bar|Café|Koffiebar|Restaurant|Snackbar|Supermarkt|Buurtwinkel|Winkel|Gemeentehuis|Politie|Ziekenhuis",
        "ca": "Forn de pa|Farmàcia|Bar|Pub|Cafeteria|Restaurant|Menjar ràpid|Supermercat|Botiga de conveniència|Botiga|Ajuntament|Policia|Hospital",
        "da": "Bageri|Apotek|Bar|Pub|Café|Restaurant|Fastfood|Supermarked|Kiosk|Butik|Rådhus|Politi|Hospital",
        "sv": "Bageri|Apotek|Bar|Pub|Kafé|Restaurang|Snabbmat|Mataffär|Närbutik|Butik|Stadshus|Polis|Sjukhus",
        "nb": "Bakeri|Apotek|Bar|Pub|Kafé|Restaurant|Hurtigmat|Supermarked|Nærbutikk|Butikk|Rådhus|Politi|Sykehus",
        "fi": "Leipomo|Apteekki|Baari|Pubi|Kahvila|Ravintola|Pikaruoka|Supermarket|Lähikauppa|Kauppa|Kaupungintalo|Poliisi|Sairaala",
        "is": "Bakarí|Apótek|Bar|Krá|Kaffihús|Veitingastaður|Skyndibiti|Matvöruverslun|Kjörbúð|Verslun|Ráðhús|Lögregla|Sjúkrahús",
        "pl": "Piekarnia|Apteka|Bar|Pub|Kawiarnia|Restauracja|Fast food|Supermarket|Sklep spożywczy|Sklep|Ratusz|Policja|Szpital",
        "cs": "Pekařství|Lékárna|Bar|Hospoda|Kavárna|Restaurace|Rychlé občerstvení|Supermarket|Potraviny|Obchod|Radnice|Policie|Nemocnice",
        "sk": "Pekáreň|Lekáreň|Bar|Krčma|Kaviareň|Reštaurácia|Rýchle občerstvenie|Supermarket|Potraviny|Obchod|Radnica|Polícia|Nemocnica",
        "sl": "Pekarna|Lekarna|Bar|Pub|Kavarna|Restavracija|Hitra hrana|Supermarket|Živilska trgovina|Trgovina|Mestna hiša|Policija|Bolnišnica",
        "hr": "Pekarnica|Ljekarna|Bar|Pivnica|Kafić|Restoran|Brza hrana|Supermarket|Prehrambena trgovina|Trgovina|Gradska vijećnica|Policija|Bolnica",
        "hu": "Pékség|Gyógyszertár|Bár|Kocsma|Kávézó|Étterem|Gyorsétterem|Szupermarket|Élelmiszerbolt|Üzlet|Városháza|Rendőrség|Kórház",
        "ro": "Brutărie|Farmacie|Bar|Pub|Cafenea|Restaurant|Fast-food|Supermarket|Magazin alimentar|Magazin|Primărie|Poliție|Spital",
        "et": "Pagariäri|Apteek|Baar|Pubi|Kohvik|Restoran|Kiirtoit|Supermarket|Toidupood|Pood|Raekoda|Politsei|Haigla",
        "lv": "Ceptuve|Aptieka|Bārs|Krogs|Kafejnīca|Restorāns|Ātrās uzkodas|Lielveikals|Pārtikas veikals|Veikals|Rātsnams|Policija|Slimnīca",
        "lt": "Kepykla|Vaistinė|Baras|Aludė|Kavinė|Restoranas|Greitas maistas|Prekybos centras|Maisto prekių parduotuvė|Parduotuvė|Rotušė|Policija|Ligoninė",
        "sq": "Furrë buke|Farmaci|Bar|Pub|Kafene|Restorant|Ushqim i shpejtë|Supermarket|Dyqan ushqimor|Dyqan|Bashkia|Policia|Spital",
        "tr": "Fırın|Eczane|Bar|Birahane|Kafe|Restoran|Fast food|Süpermarket|Bakkal|Mağaza|Belediye|Polis|Hastane",
        "el": "Φούρνος|Φαρμακείο|Μπαρ|Παμπ|Καφέ|Εστιατόριο|Γρήγορο φαγητό|Σούπερ μάρκετ|Παντοπωλείο|Κατάστημα|Δημαρχείο|Αστυνομία|Νοσοκομείο",
        "ru": "Пекарня|Аптека|Бар|Паб|Кафе|Ресторан|Фастфуд|Супермаркет|Продукты|Магазин|Мэрия|Полиция|Больница",
        "uk": "Пекарня|Аптека|Бар|Паб|Кафе|Ресторан|Швидка їжа|Супермаркет|Продукти|Магазин|Міська рада|Поліція|Лікарня",
        "bg": "Пекарна|Аптека|Бар|Кръчма|Кафене|Ресторант|Бързо хранене|Супермаркет|Хранителни стоки|Магазин|Кметство|Полиция|Болница",
        "sr": "Пекара|Апотека|Бар|Паб|Кафић|Ресторан|Брза храна|Супермаркет|Продавница хране|Продавница|Градска кућа|Полиција|Болница",
        "mk": "Пекарница|Аптека|Бар|Паб|Кафуле|Ресторан|Брза храна|Супермаркет|Продавница за храна|Продавница|Општина|Полиција|Болница",
        "hy": "Հացատուն|Դեղատուն|Բար|Փաբ|Սրճարան|Ռեստորան|Արագ սնունդ|Սուպերմարկետ|Մթերային խանութ|Խանութ|Քաղաքապետարան|Ոստիկանություն|Հիվանդանոց",
        "ka": "საცხობი|აფთიაქი|ბარი|პაბი|კაფე|რესტორანი|სწრაფი კვება|სუპერმარკეტი|სურსათის მაღაზია|მაღაზია|მერია|პოლიცია|საავადმყოფო",
        "ar": "مخبز|صيدلية|بار|حانة|مقهى|مطعم|وجبات سريعة|سوبر ماركت|بقالة|متجر|البلدية|الشرطة|مستشفى",
        "he": "מאפייה|בית מרקחת|בר|פאב|בית קפה|מסעדה|מזון מהיר|סופרמרקט|מכולת|חנות|עירייה|משטרה|בית חולים",
        "fa": "نانوایی|داروخانه|بار|میخانه|کافه|رستوران|فست‌فود|سوپرمارکت|خواربارفروشی|فروشگاه|شهرداری|پلیس|بیمارستان",
        "ur": "بیکری|دواخانہ|بار|مے خانہ|کیفے|ریستوران|فاسٹ فوڈ|سپر مارکیٹ|کریانہ اسٹور|دکان|بلدیہ|پولیس|ہسپتال",
        "hi": "बेकरी|दवा की दुकान|बार|पब|कैफ़े|रेस्तराँ|फ़ास्ट फ़ूड|सुपरमार्केट|किराना दुकान|दुकान|नगर भवन|पुलिस|अस्पताल",
        "ne": "बेकरी|औषधि पसल|बार|पब|क्याफे|रेस्टुरेन्ट|फास्ट फुड|सुपरमार्केट|किराना पसल|पसल|नगरपालिका|प्रहरी|अस्पताल",
        "bn": "বেকারি|ফার্মেসি|বার|পাব|ক্যাফে|রেস্তোরাঁ|ফাস্ট ফুড|সুপারমার্কেট|মুদি দোকান|দোকান|পৌরসভা|পুলিশ|হাসপাতাল",
        "th": "ร้านเบเกอรี่|ร้านขายยา|บาร์|ผับ|ร้านกาแฟ|ร้านอาหาร|อาหารจานด่วน|ซูเปอร์มาร์เก็ต|ร้านสะดวกซื้อ|ร้านค้า|เทศบาล|ตำรวจ|โรงพยาบาล",
        "vi": "Tiệm bánh|Nhà thuốc|Quán bar|Quán bia|Quán cà phê|Nhà hàng|Đồ ăn nhanh|Siêu thị|Cửa hàng tiện lợi|Cửa hàng|Tòa thị chính|Công an|Bệnh viện",
        "id": "Toko Roti|Apotek|Bar|Pub|Kafe|Restoran|Makanan Cepat Saji|Supermarket|Minimarket|Toko|Balai Kota|Polisi|Rumah Sakit",
        "ms": "Kedai Roti|Farmasi|Bar|Pub|Kafe|Restoran|Makanan Segera|Pasar Raya|Kedai Serbaneka|Kedai|Dewan Bandaraya|Polis|Hospital",
        "sw": "Duka la Mikate|Duka la Dawa|Baa|Baa|Mkahawa|Mkahawa|Chakula cha Haraka|Duka Kuu|Duka la Vyakula|Duka|Ukumbi wa Jiji|Polisi|Hospitali",
        "zh-hans": "面包店|药店|酒吧|酒馆|咖啡馆|餐厅|快餐店|超市|便利店|商店|市政厅|公安|医院",
        "zh-hant": "麵包店|藥局|酒吧|酒館|咖啡館|餐廳|速食店|超市|便利商店|商店|市政廳|警察局|醫院",
        "ja": "パン屋|薬局|バー|パブ|喫茶店|レストラン|ファストフード|スーパーマーケット|コンビニ|商店|市役所|警察署|病院",
        "ko": "빵집|약국|바|펍|카페|식당|패스트푸드|슈퍼마켓|편의점|상점|시청|경찰서|병원",
    }.items()
}

# Country defaults come from the same ISO alpha-2 codes as the regional road rules. A mapped language can override them.
_COUNTRY_LANGUAGES = {
    country: language
    for language, countries in {
        "fr": "FR MC GP GF BL MF MQ RE YT NC PF PM WF HT SN CI BJ BF TG GN ML NE CG CD GA CM TD",
        "de": "DE AT CH LI LU", "it": "IT SM VA", "ca": "AD",
        "es": "ES MX AR BO CL CO CR CU DO EC SV GQ GT HN NI PA PE PR PY UY VE",
        "pt": "PT AO CV GW MZ ST TL", "pt-br": "BR", "nl": "NL BE SR AW CW SX BQ",
        "da": "DK", "sv": "SE AX", "nb": "NO SJ BV", "fi": "FI", "is": "IS",
        "pl": "PL", "cs": "CZ", "sk": "SK", "sl": "SI", "hr": "HR BA", "hu": "HU", "ro": "RO MD",
        "et": "EE", "lv": "LV", "lt": "LT", "sq": "AL XK", "tr": "TR", "el": "GR CY",
        "ru": "RU BY KZ KG", "uk": "UA", "bg": "BG", "sr": "RS ME", "mk": "MK", "hy": "AM", "ka": "GE",
        "ar": "AE BH DZ EG IQ JO KW LB LY MA MR OM PS QA SA SD SY TN YE EH",
        "he": "IL", "fa": "IR AF", "ur": "PK", "hi": "IN", "ne": "NP", "bn": "BD",
        "th": "TH", "vi": "VN", "id": "ID", "ms": "MY BN", "sw": "TZ KE",
        "zh-hans": "CN", "zh-hant": "TW HK MO", "ja": "JP", "ko": "KR KP",
    }.items()
    for country in countries.split()
}


def _language(value):
    return (value or "").strip().lower().removeprefix("name:").replace("_", "-")


def _language_keys(language, default):
    """Allow a regional or script code to use the language's base code when looking up mapped names."""
    if language == "zh":
        return (default if default in ("zh-hans", "zh-hant") else "zh-hans", "zh")
    if language in ("zh-tw", "zh-hk", "zh-mo"):
        return (language, "zh-hant", "zh")
    if language in ("zh-cn", "zh-sg"):
        return (language, "zh-hans", "zh")
    if language in ("nb", "no", "nn"):
        return (language, "nb" if language != "nb" else "no")
    parts = language.split("-")
    return tuple("-".join(parts[:end]) for end in range(len(parts), 0, -1))


def language_for(country):
    """The default sign language for a country code (English when no default is available)."""
    return _COUNTRY_LANGUAGES.get((country or "").strip().upper(), "en")


def generic_label(category, country=None, *, language=None):
    """The localized category heading, or an empty string for an unknown category."""
    default = language_for(country)
    for code in (*_language_keys(_language(language) or default, default), default, "en"):
        if code in TRANSLATIONS:
            return TRANSLATIONS[code].get(category, "")
    return ""


def _text(value):
    if not isinstance(value, str):
        return ""
    clean = "".join(" " if unicodedata.category(char) == "Cc" else char for char in value)
    return unicodedata.normalize("NFC", " ".join(clean.split()))


def label(category, country=None, *, local_name="", name="", names=None, brand="", language=None):
    """Use mapped wording when available, with a localized category heading for unnamed places."""
    local = _text(local_name)
    if local:
        return local
    if names:
        localized = {_language(key): _text(value) for key, value in names.items()}
        default = language_for(country)
        preferred = _language(language) or default
        for code in _language_keys(preferred, default):
            if localized.get(code):
                return localized[code]
    return _text(name) or _text(brand) or generic_label(category, country, language=language)
