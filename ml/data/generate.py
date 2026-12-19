"""Generate a labelled training set of scam / genuine messages for Scam Saathi.

    python3 ml/data/generate.py            -> writes ml/data/generated.jsonl

Each output line: {"text", "label" (1 = scam, 0 = genuine), "lang", "group", "source"}
"group" names the template a message came from, so cross-validation can hold out whole
templates and measure how well the model handles phrasing it has never seen.

Scam messages are built from parts (pretext + demand + pressure) so the model learns the
pieces rather than memorising whole sentences. Genuine messages deliberately include hard
cases: bank alerts, OTPs, delivery notices, and safety advisories that mention "OTP",
"KYC", "police" or "digital arrest".

The same augmentations (typos, leetspeak, emoji, case, punctuation loss) are applied to
both classes at the same rate, so the model cannot learn "emoji means scam".
"""
import json
import os
import random

rng = random.Random(1109)
HERE = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------ slot values
BANKS = ["SBI", "HDFC", "ICICI", "Axis Bank", "PNB", "Kotak", "Bank of Baroda", "Canara Bank", "Union Bank", "IndusInd"]
BRANDS = ["Amazon", "Flipkart", "Myntra", "Meesho", "Swiggy", "Zomato", "Paytm", "PhonePe", "Google Pay", "Jio", "Airtel"]
COURIERS = ["FedEx", "DHL", "Blue Dart", "India Post", "DTDC", "Delhivery", "Ekart"]
AGENCIES = ["CBI", "Mumbai Police", "Delhi Police", "Customs", "Narcotics Bureau", "ED", "TRAI", "Cyber Crime Cell", "RBI", "Income Tax Dept"]
NAMES = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali", "Rohit", "Pooja", "Arjun", "Neha", "Suresh", "Kavita",
         "Rakesh", "Sunita", "Imran", "Fatima", "Joseph", "Meera", "Sourav", "Riya", "Debashish", "Ananya"]
CITIES = ["Delhi", "Mumbai", "Kolkata", "Pune", "Lucknow", "Patna", "Jaipur", "Bhopal", "Indore", "Siliguri", "Kanpur", "Guwahati"]
APPS = ["AnyDesk", "TeamViewer", "QuickSupport", "RustDesk"]
SHORT = ["bit.ly", "tinyurl.com", "is.gd", "cutt.ly", "rb.gy", "t.ly", "shorturl.at"]
BAD_TLDS = ["xyz", "top", "online", "site", "co", "in.net", "info", "live", "click", "buzz", "shop"]
BAD_WORDS = ["kyc", "update", "verify", "secure", "refund", "reward", "claim", "pm-yojana", "echallan", "fastag",
             "bijli", "bill", "sbi", "hdfc", "aadhaar", "pan", "subsidy", "gift", "bonus", "login", "help", "redeliver"]
GOOD_URLS = ["sbi.co.in", "hdfcbank.com", "icicibank.com", "amazon.in", "flipkart.com", "irctc.co.in", "uidai.gov.in",
             "incometax.gov.in", "pmkisan.gov.in", "bescom.co.in", "wbsedcl.in", "jio.com", "airtel.in", "npci.org.in",
             "parivahan.gov.in", "cybercrime.gov.in", "swiggy.com", "zomato.com"]
RELATIVES_EN = ["mom", "mum", "dad", "papa", "mummy", "uncle", "aunty", "didi", "bhaiya", "sis"]
RELATIVES_HL = ["mummy", "papa", "bhaiya", "didi", "chachu", "mamu", "beta", "bhai"]


def r(xs):
    return rng.choice(xs)


def phone():
    p = str(rng.choice([6, 7, 8, 9])) + "".join(str(rng.randint(0, 9)) for _ in range(9))
    style = rng.random()
    if style < 0.2:
        return "+91 " + p
    if style < 0.35:
        return p[:5] + " " + p[5:]
    return p


def amount(lo, hi):
    v = rng.randint(lo, hi)
    if v > 1000:
        v = round(v, -2)
    return v


def money_en(lo=200, hi=50000):
    v = amount(lo, hi)
    s = f"{v:,}" if rng.random() < 0.5 else str(v)
    return r([f"Rs {s}", f"Rs.{s}", f"₹{s}", f"INR {s}", f"{s} rupees", f"Rs. {s}/-"])


def money_hl(lo=200, hi=50000):
    v = amount(lo, hi)
    return r([f"{v} rupaye", f"{v} rs", f"₹{v}", f"Rs {v}", f"{v} rupay", str(v)])


def money_hi(lo=200, hi=50000):
    v = amount(lo, hi)
    return r([f"{v} रुपये", f"₹{v}", f"{v} रु.", f"रु {v}"])


def money_bn(lo=200, hi=50000):
    v = amount(lo, hi)
    digits = str(v)
    if rng.random() < 0.4:
        digits = digits.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
    return r([f"{digits} টাকা", f"₹{digits}", f"{digits}/- টাকা"])


def bad_url():
    if rng.random() < 0.4:
        return f"{r(SHORT)}/{''.join(rng.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(rng.randint(4, 7)))}"
    w = r(BAD_WORDS)
    w2 = r(BAD_WORDS)
    host = r([f"{w}-{w2}", f"{w}{rng.randint(1, 99)}", f"{w}-india", f"my{w}", f"{w}-{r(['portal', 'online', 'center', 'gov'])}"])
    url = f"{host}.{r(BAD_TLDS)}"
    if rng.random() < 0.4:
        url += "/" + r(["login", "verify", "claim", "update", "pay", "kyc", "form"])
    if rng.random() < 0.3:
        url = r(["http://", "https://", "www."]) + url
    return url


def good_url():
    u = r(GOOD_URLS)
    return r([u, "www." + u, "https://www." + u])


def apk():
    return r(["", "", "PM_", "Bijli_", "Echallan_", "Bank_", "KYC_"]) + r(["Update", "Verify", "Service", "Support", "Reward", "App"]) + r(["", "_v2", "2026"]) + ".apk"


def fill(t, lang):
    money = {"en": money_en, "hl": money_hl, "hi": money_hi, "bn": money_bn}[lang]
    rep = {
        "{amt}": lambda: money(200, 50000),
        "{small}": lambda: money(10, 999),
        "{fee}": lambda: money(99, 12500),
        "{big}": lambda: money(50000, 2500000),
        "{phone}": phone,
        "{bad_url}": bad_url,
        "{good_url}": good_url,
        "{bank}": lambda: r(BANKS),
        "{brand}": lambda: r(BRANDS),
        "{courier}": lambda: r(COURIERS),
        "{agency}": lambda: r(AGENCIES),
        "{name}": lambda: r(NAMES),
        "{city}": lambda: r(CITIES),
        "{app}": lambda: r(APPS),
        "{apk}": apk,
        "{otp}": lambda: str(rng.randint(1000, 999999)),
        "{acct}": lambda: r(["XX", "xx", "*", "XXXX"]) + str(rng.randint(1000, 9999)),
        "{date}": lambda: f"{rng.randint(1, 28):02d}-{rng.randint(1, 12):02d}-{r(['26', '2026', '27'])}",
        "{time}": lambda: f"{rng.randint(1, 12)}:{r(['00', '15', '30', '45'])} {r(['AM', 'PM', 'am', 'pm'])}",
        "{hrs}": lambda: str(r([2, 6, 12, 24, 48])),
        "{rel}": lambda: r(RELATIVES_EN if lang == "en" else RELATIVES_HL),
        "{n}": lambda: str(rng.randint(2, 30)),
        "{pnr}": lambda: str(rng.randint(10 ** 9, 10 ** 10 - 1)),
        "{order}": lambda: f"{rng.randint(100, 999)}-{rng.randint(1000000, 9999999)}",
    }
    for k, f in rep.items():
        while k in t:
            t = t.replace(k, f(), 1)
    return t


# ------------------------------------------------------------------ scam parts
# Each category: per language, "pre" (pretext) and "ask" (the demand). A message is
# pre + ask (+ optional pressure / sign-off). Some categories also have whole templates ("full").
SCAM = {
    "otp": {
        "en": {"pre": ["Dear customer, a transaction of {amt} is pending on your {bank} account.",
                       "This is {bank} customer service, we noticed suspicious login on your account.",
                       "Your {brand} account will be locked due to wrong attempts.",
                       "Sir, I am calling from {bank} card department to upgrade your card limit.",
                       "Your refund of {amt} from {brand} is ready."],
                "ask": ["Please share the OTP you just received to cancel it.",
                        "Tell me the 6 digit code sent to your mobile to verify.",
                        "Forward the OTP to this number {phone} to stop it.",
                        "Send the verification code you received to complete the process.",
                        "Read out the OTP so our executive can confirm your identity."]},
        "hl": {"pre": ["Sir aapke {bank} account se {amt} ka transaction hone wala hai.",
                       "Main {bank} head office se bol raha hoon, aapka card band hone wala hai.",
                       "Aapka {brand} refund {amt} ka process ho raha hai.",
                       "Aapke credit card ki limit badhani hai."],
                "ask": ["Jo OTP aaya hai woh bata dijiye.",
                        "Abhi aapke phone pe code aayega, woh share kar do.",
                        "OTP is number pe bhej do {phone}.",
                        "Verification ke liye OTP batao jaldi."]},
        "hi": {"pre": ["आपके {bank} खाते से {amt} का लेनदेन होने वाला है।",
                       "मैं {bank} से बोल रहा हूं, आपका कार्ड बंद होने वाला है।",
                       "आपका रिफंड {amt} तैयार है।"],
                "ask": ["जो ओटीपी आया है वह बताइए।", "अपने मोबाइल पर आया कोड तुरंत भेजें।", "ओटीपी इस नंबर पर भेजें {phone}।"]},
        "bn": {"pre": ["আপনার {bank} অ্যাকাউন্ট থেকে {amt} লেনদেন হতে চলেছে।", "আমি {bank} থেকে বলছি, আপনার কার্ড বন্ধ হয়ে যাবে।",
                       "আপনার রিফান্ড {amt} প্রস্তুত।"],
                "ask": ["যে ওটিপি এসেছে সেটা বলুন।", "আপনার ফোনে আসা কোডটি এখনই পাঠান।", "ওটিপি এই নম্বরে পাঠান {phone}।"]},
    },
    "kyc": {
        "en": {"pre": ["Your SIM card will be blocked within {hrs} hours as your KYC is incomplete.",
                       "Dear user, your {bank} account KYC has expired.",
                       "Your PAN is not linked, your {bank} NetBanking will be deactivated today.",
                       "Your Aadhaar has been used in suspicious activity.",
                       "Your FASTag KYC is pending and the tag will be blacklisted.",
                       "Your LPG gas connection KYC is pending, supply will be stopped.",
                       "Your mobile number will be disconnected by TRAI due to incomplete verification."],
                "ask": ["Update immediately at {bad_url}", "Call our KYC officer on {phone} to complete it.",
                        "Click {bad_url} to verify now.", "Download {apk} and complete e-KYC.",
                        "Share your Aadhaar and PAN number on WhatsApp {phone}.",
                        "Complete the process on this link {bad_url} to avoid suspension."]},
        "hl": {"pre": ["Aapka SIM {hrs} ghante mein band ho jayega, KYC pending hai.",
                       "Aapke {bank} account ka KYC expire ho gaya hai.",
                       "Aapka PAN link nahi hai, account aaj band ho jayega.",
                       "Aapka FASTag blacklist hone wala hai, KYC update nahi hai.",
                       "Gas connection ka KYC pending hai, supply ruk jayegi."],
                "ask": ["Turant is link pe update karo {bad_url}", "Is number pe call karo {phone}.",
                        "Ye app download karo {apk} aur KYC karo.", "Aadhaar aur PAN number WhatsApp karo {phone}."]},
        "hi": {"pre": ["आपका सिम {hrs} घंटे में बंद हो जाएगा, केवाईसी अधूरा है।", "आपके {bank} खाते का केवाईसी समाप्त हो गया है।",
                       "आपका पैन लिंक नहीं है, खाता आज बंद हो जाएगा।", "आपका आधार संदिग्ध गतिविधि में इस्तेमाल हुआ है।",
                       "आपका गैस कनेक्शन केवाईसी के बिना बंद हो जाएगा।"],
                "ask": ["तुरंत इस लिंक पर अपडेट करें {bad_url}", "इस नंबर पर कॉल करें {phone}।", "यह ऐप डाउनलोड करें {apk}।",
                        "अपना आधार और पैन नंबर व्हाट्सएप करें {phone}।"]},
        "bn": {"pre": ["আপনার সিম {hrs} ঘণ্টার মধ্যে বন্ধ হয়ে যাবে, কেওয়াইসি অসম্পূর্ণ।", "আপনার {bank} অ্যাকাউন্টের কেওয়াইসি মেয়াদ শেষ।",
                       "আপনার প্যান লিঙ্ক করা নেই, অ্যাকাউন্ট আজ বন্ধ হবে।", "আপনার গ্যাস সংযোগ কেওয়াইসি ছাড়া বন্ধ হয়ে যাবে।"],
                "ask": ["এখনই এই লিঙ্কে আপডেট করুন {bad_url}", "এই নম্বরে ফোন করুন {phone}।", "এই অ্যাপটি ডাউনলোড করুন {apk}।",
                        "আধার ও প্যান নম্বর হোয়াটসঅ্যাপ করুন {phone}।"]},
    },
    "bank_threat": {
        "en": {"pre": ["Your {bank} account has been temporarily suspended due to unusual activity.",
                       "Your debit card is blocked.", "Your credit card reward points worth {amt} expire today.",
                       "Alert: your {bank} account will be frozen by RBI order.",
                       "Dear customer, {amt} was debited from your account for an unknown purchase."],
                "ask": ["Reactivate at {bad_url}", "Redeem now at {bad_url} before they lapse.",
                        "Enter your card number, expiry and CVV at {bad_url} to unblock.",
                        "Call {phone} immediately to reverse it.", "Login here to verify your identity {bad_url}"]},
        "hl": {"pre": ["Aapka {bank} account suspend kar diya gaya hai.", "Aapka ATM card block ho gaya hai.",
                       "Aapke reward points {amt} ke aaj expire ho rahe hain.", "Aapke account se {amt} kat gaye hain."],
                "ask": ["Dobara chalu karne ke liye yahan login karein {bad_url}", "Turant call karo {phone}.",
                        "Card number aur CVV bhejo verify ke liye.", "Abhi redeem karo {bad_url}"]},
        "hi": {"pre": ["आपका {bank} खाता निलंबित कर दिया गया है।", "आपका एटीएम कार्ड ब्लॉक हो गया है।", "आपके रिवॉर्ड पॉइंट {amt} आज समाप्त हो रहे हैं।"],
               "ask": ["दोबारा चालू करने के लिए यहां लॉगिन करें {bad_url}", "तुरंत कॉल करें {phone}।", "कार्ड नंबर और सीवीवी भेजें।"]},
        "bn": {"pre": ["আপনার {bank} অ্যাকাউন্ট স্থগিত করা হয়েছে।", "আপনার এটিএম কার্ড ব্লক হয়ে গেছে।", "আপনার রিওয়ার্ড পয়েন্ট {amt} আজ শেষ হয়ে যাবে।"],
               "ask": ["আবার চালু করতে এখানে লগইন করুন {bad_url}", "এখনই ফোন করুন {phone}।", "কার্ড নম্বর ও সিভিভি পাঠান।"]},
    },
    "upi": {
        "en": {"pre": ["Sorry, I sent {amt} to your number by mistake on {brand}.",
                       "Hi, I accidentally transferred {amt} to you, it was meant for my brother.",
                       "I am an army officer posted in {city}, I want to buy your item listed on OLX.",
                       "You have received a payment request of {amt}.",
                       "Your cashback of {amt} is waiting."],
                "ask": ["Please return it to this number, I need it urgently.",
                        "Just scan the QR code I send and enter your UPI PIN to receive the money.",
                        "Approve the request and enter PIN to receive the amount.",
                        "Kindly send it back on {phone}, it is for hospital bills.",
                        "Accept the collect request to get it credited."]},
        "hl": {"pre": ["Bhai galti se aapko {amt} bhej diye.", "Sir maine galti se aapke Paytm mein {amt} transfer kar diye.",
                       "Main army mein hoon, aapka saman OLX pe dekha, khareedna hai.", "Aapka cashback {amt} ka aaya hai."],
                "ask": ["Please wapas bhej do, bahut zaroori hai.", "QR code scan karo aur PIN daalo paisa receive karne ke liye.",
                        "Is number pe wapas kar do {phone}.", "Request accept karo aur UPI PIN dalo."]},
        "hi": {"pre": ["भाई गलती से आपके खाते में {amt} चले गए।", "मैंने गलती से आपको {amt} भेज दिए।", "आपका कैशबैक {amt} आया है।"],
               "ask": ["कृपया वापस भेज दीजिए, बहुत जरूरी है।", "क्यूआर कोड स्कैन करें और पैसे पाने के लिए पिन डालें।", "इस नंबर पर वापस कर दीजिए {phone}।"]},
        "bn": {"pre": ["দাদা ভুল করে আপনার অ্যাকাউন্টে {amt} চলে গেছে।", "আমি ভুল করে আপনাকে {amt} পাঠিয়ে দিয়েছি।", "আপনার ক্যাশব্যাক {amt} এসেছে।"],
               "ask": ["দয়া করে ফেরত পাঠিয়ে দিন, খুব দরকার।", "কিউআর কোড স্ক্যান করে টাকা পেতে পিন দিন।", "এই নম্বরে ফেরত দিন {phone}।"]},
    },
    "govt": {
        "en": {"pre": ["Your PM Kisan installment is on hold.", "Income tax refund of {amt} approved for you.",
                       "Scholarship of {amt} sanctioned under PM scheme for your child.",
                       "You are eligible for free solar panel under PM Surya Ghar scheme.",
                       "Government is giving {amt} to all women under new yojana."],
                "ask": ["Complete e-KYC at {bad_url}", "Verify your bank details at {bad_url} to receive it.",
                        "Pay {fee} verification charge to release the amount.", "Install {apk} to apply.",
                        "Register before tonight at {bad_url}"]},
        "hl": {"pre": ["Aapki PM Kisan ki kist ruk gayi hai.", "Sarkar sabhi mahilaon ko {amt} de rahi hai.",
                       "Aapke bachche ko {amt} scholarship mili hai.", "Aapka income tax refund {amt} approve hua hai."],
                "ask": ["eKYC ke liye ye app download karo {apk}", "Is link pe form bharo {bad_url}", "{fee} registration fee bharo paisa paane ke liye."]},
        "hi": {"pre": ["आपकी पीएम किसान की किस्त रुक गई है।", "सरकार सभी महिलाओं को {amt} दे रही है।", "आपके बच्चे को {amt} छात्रवृत्ति मिली है।"],
               "ask": ["ईकेवाईसी के लिए यह ऐप डाउनलोड करें {apk}", "इस लिंक पर फॉर्म भरें {bad_url}", "राशि पाने के लिए {fee} शुल्क जमा करें।"]},
        "bn": {"pre": ["আপনার পিএম কিষাণের কিস্তি আটকে গেছে।", "সরকার সব মহিলাকে {amt} দিচ্ছে।", "আপনার সন্তানের {amt} বৃত্তি মঞ্জুর হয়েছে।"],
               "ask": ["ই-কেওয়াইসি করতে এই অ্যাপ ডাউনলোড করুন {apk}", "এই লিঙ্কে ফর্ম পূরণ করুন {bad_url}", "টাকা পেতে {fee} ফি জমা দিন।"]},
    },
    "lottery": {
        "en": {"pre": ["Congratulations! Your number has won {big} in the {brand} lucky draw.",
                       "You are selected for KBC prize of {big}.",
                       "{brand} anniversary gift: you have won a free iPhone.",
                       "Dear winner, your mobile number won {big} in the international lottery.",
                       "You have been selected for a special Diwali reward of {amt}."],
                "ask": ["To claim, pay {fee} processing fee.", "Claim here {bad_url}", "Send {fee} as GST to receive the prize.",
                        "Contact our manager on WhatsApp {phone}.", "Share your bank details to transfer the prize."]},
        "hl": {"pre": ["Badhai ho! Aapka KBC mein {big} ka inaam nikla hai.", "Aapne {brand} lucky draw mein {big} jeete hain.",
                       "Aapko Diwali gift mein naya phone mila hai."],
                "ask": ["Processing charge {fee} jama karo.", "Inaam lene ke liye is number pe call karo {phone}.", "Yahan claim karo {bad_url}"]},
        "hi": {"pre": ["बधाई हो! आपने {big} की लॉटरी जीती है।", "आपका केबीसी में {big} का इनाम निकला है।", "आपको दिवाली उपहार में नया फोन मिला है।"],
               "ask": ["इनाम पाने के लिए {fee} टैक्स जमा करें।", "इस नंबर पर संपर्क करें {phone}।", "यहां क्लेम करें {bad_url}"]},
        "bn": {"pre": ["অভিনন্দন! আপনি {big} লটারি জিতেছেন।", "আপনার নম্বর লাকি ড্রতে {big} জিতেছে।", "আপনি পুজোর বিশেষ উপহার পেয়েছেন।"],
               "ask": ["পুরস্কার পেতে {fee} প্রসেসিং ফি জমা দিন।", "এই নম্বরে যোগাযোগ করুন {phone}।", "এখানে দাবি করুন {bad_url}"]},
    },
    "job": {
        "en": {"pre": ["We are hiring! Earn {amt} daily by liking YouTube videos.", "Part time job: rate hotels on Google and earn {amt} per day.",
                       "Hi, I am {name} from HR at a leading MNC. You are shortlisted for a work from home role.",
                       "Simple online tasks, payment same day, no experience needed.",
                       "Data entry job from home, salary {amt} per month."],
                "ask": ["Join our Telegram group to start.", "Pay {fee} registration fee to confirm your slot.",
                        "Contact on WhatsApp {phone}.", "Deposit {fee} to unlock the premium tasks.", "Apply at {bad_url}"]},
        "hl": {"pre": ["Ghar baithe kamao {amt} roz, sirf videos like karne hain.", "Part time kaam, roz {amt} pakka.",
                       "Online job hai, 2 ghante kaam, {amt} mahina."],
                "ask": ["Telegram join karo.", "Joining fee {fee} bhejo.", "WhatsApp karo {phone}.", "Task unlock karne ke liye {fee} jama karo."]},
        "hi": {"pre": ["घर बैठे रोज {amt} कमाएं, सिर्फ वीडियो लाइक करने हैं।", "पार्ट टाइम नौकरी, रोज {amt} पक्का।", "ऑनलाइन काम, महीने के {amt}।"],
               "ask": ["टेलीग्राम पर जुड़ें।", "जॉइनिंग फीस {fee} भेजें।", "व्हाट्सएप करें {phone}।"]},
        "bn": {"pre": ["বাড়িতে বসে প্রতিদিন {amt} আয় করুন, শুধু ভিডিও লাইক করুন।", "পার্ট টাইম কাজ, প্রতিদিন {amt} নিশ্চিত।", "অনলাইন কাজ, মাসে {amt}।"],
               "ask": ["টেলিগ্রামে যোগ দিন।", "যোগদান ফি {fee} পাঠান।", "হোয়াটসঅ্যাপ করুন {phone}।"]},
    },
    "loan": {
        "en": {"pre": ["Get a personal loan of {big} in 10 minutes.", "Pre-approved loan of {big}, no CIBIL check, no documents.",
                       "Instant loan approved for you at 0% interest."],
                "ask": ["Pay only {fee} processing fee to get approval.", "Download {apk} to receive the money.", "Call {phone} now.",
                        "Apply here {bad_url}"]},
        "hl": {"pre": ["Loan approve ho gaya hai {big} ka, bina document ke.", "Turant loan paao {big}, CIBIL ki zarurat nahi."],
               "ask": ["Bas {fee} file charge bhejo.", "Ye app download karo {apk}.", "Call karo {phone}."]},
        "hi": {"pre": ["बिना कागज के {big} का लोन तुरंत पाएं।", "आपका {big} का लोन मंजूर हो गया है।"],
               "ask": ["प्रोसेसिंग फीस {fee} भेजें।", "यह ऐप डाउनलोड करें {apk}।", "कॉल करें {phone}।"]},
        "bn": {"pre": ["কোনো কাগজ ছাড়াই {big} লোন পান।", "আপনার {big} লোন মঞ্জুর হয়েছে।"],
               "ask": ["প্রসেসিং ফি {fee} পাঠান।", "এই অ্যাপ ডাউনলোড করুন {apk}।", "ফোন করুন {phone}।"]},
    },
    "electricity": {
        "en": {"pre": ["Dear consumer, your electricity power will be disconnected tonight at {time}.",
                       "Your previous month bill was not updated, power connection will be cut today.",
                       "Electricity Dept: your meter will be removed due to pending bill."],
                "ask": ["Immediately contact electricity officer {phone}.", "Pay now at {bad_url}", "Call {phone} to avoid disconnection."]},
        "hl": {"pre": ["Aapka bijli connection aaj raat {time} baje kaat diya jayega.", "Pichle mahine ka bill update nahi hua, light kat jayegi."],
               "ask": ["Turant bijli adhikari ko call karo {phone}.", "Yahan pay karo {bad_url}"]},
        "hi": {"pre": ["आपकी बिजली आज रात {time} बजे काट दी जाएगी।", "पिछला बिल अपडेट नहीं है, कनेक्शन कट जाएगा।"],
               "ask": ["तुरंत बिजली अधिकारी से संपर्क करें {phone}।", "यहां भुगतान करें {bad_url}"]},
        "bn": {"pre": ["আপনার বিদ্যুৎ সংযোগ আজ রাতে কেটে দেওয়া হবে।", "আগের বিল আপডেট হয়নি, লাইন কেটে যাবে।"],
               "ask": ["এখনই বিদ্যুৎ অফিসারকে ফোন করুন {phone}।", "এখানে পেমেন্ট করুন {bad_url}"]},
    },
    "authority": {
        "en": {"pre": ["Your {courier} package contains illegal drugs and fake passports.",
                       "This is {agency}. A case has been registered against your Aadhaar for money laundering.",
                       "Your mobile number is linked to illegal activity, an arrest warrant is issued.",
                       "Your son has been arrested by {city} police.",
                       "You are under digital arrest as per {agency} order."],
                "ask": ["Do not disconnect the call and do not tell anyone.", "Stay on video call until verification is complete.",
                        "Transfer {amt} to the RBI verification account to clear your name.",
                        "Pay {amt} immediately to settle the case.", "Press 9 to speak to the officer."]},
        "hl": {"pre": ["Main {agency} se bol raha hoon, aapke Aadhaar se money laundering hui hai.",
                       "Aapka beta police station mein hai.", "Aapke naam ka parcel pakda gaya hai jisme drugs hain."],
                "ask": ["Video call pe rahiye aur kisi ko mat batana.", "Case khatam karne ke liye {amt} abhi bhejo.", "Warna FIR ho jayegi, turant paise bhejo."]},
        "hi": {"pre": ["मैं {agency} से बोल रहा हूं, आपके आधार से अवैध लेनदेन हुआ है।", "आपका बेटा थाने में है।", "आपके नाम का पार्सल पकड़ा गया है जिसमें ड्रग्स हैं।"],
               "ask": ["वीडियो कॉल पर रहिए और किसी को मत बताइए।", "मामला खत्म करने के लिए {amt} भेजें।", "गिरफ्तारी से बचने के लिए तुरंत पैसे ट्रांसफर करें।"]},
        "bn": {"pre": ["আমি {agency} থেকে বলছি, আপনার আধার দিয়ে অবৈধ লেনদেন হয়েছে।", "আপনার ছেলে থানায় আছে।", "আপনার নামে পার্সেলে মাদক পাওয়া গেছে।"],
               "ask": ["ভিডিও কলে থাকুন, কাউকে বলবেন না।", "কেস মেটাতে {amt} পাঠান।", "গ্রেফতার এড়াতে এখনই টাকা পাঠান।"]},
    },
    "investment": {
        "en": {"pre": ["Join our VIP stock tips group, 300% returns last month.", "Crypto mining plan: your money doubles in 30 days.",
                       "Guaranteed daily profit of 5% on your investment.", "Invest {amt} and get {big} in one month."],
                "ask": ["Limited seats, deposit {fee} to start.", "Download our trading app {bad_url}", "Contact our advisor on WhatsApp {phone}."]},
        "hl": {"pre": ["Share market tips free, roz 10% profit pakka.", "Paisa double karne ka mauka, 30 din mein.", "{amt} lagao aur mahine mein {big} pao."],
               "ask": ["WhatsApp group join karo {phone}.", "Abhi {fee} invest karo.", "Is app pe trading karo {bad_url}"]},
        "hi": {"pre": ["शेयर बाजार टिप्स, रोज 10% मुनाफा पक्का।", "30 दिन में पैसा दोगुना।"],
               "ask": ["व्हाट्सएप ग्रुप से जुड़ें {phone}।", "अभी {fee} निवेश करें।"]},
        "bn": {"pre": ["শেয়ার বাজার টিপস, প্রতিদিন ১০% লাভ নিশ্চিত।", "৩০ দিনে টাকা দ্বিগুণ।"],
               "ask": ["হোয়াটসঅ্যাপ গ্রুপে যোগ দিন {phone}।", "এখনই {fee} বিনিয়োগ করুন।"]},
    },
    "family": {
        "en": {"pre": ["Hi {rel}, this is my new number, my old phone fell in water.", "Hello dear, I am stuck at the airport and my card is not working.",
                       "Uncle, I am {name}'s friend, he met with an accident and is in ICU.", "Hey it's me, I lost my wallet in {city}.",
                       "Hi {rel}, my phone is broken, using a friend's number."],
                "ask": ["Can you send {amt} urgently, I will explain later.", "Please help me with some money, I will return tomorrow.",
                        "Doctors need {amt} deposit right now, send to my UPI.", "Please GPay {amt} to this number, don't tell anyone yet."]},
        "hl": {"pre": ["{rel} mera phone kharab ho gaya, ye mera naya number hai.", "Bhai mera account freeze ho gaya hai.",
                       "Main {name} ka dost bol raha hoon, uska accident ho gaya."],
                "ask": ["Ek urgent payment karni hai, {amt} bhej do please.", "Isi number pe GPay kar do, kal wapas kar dunga.",
                        "Hospital mein {amt} jama karna hai, jaldi bhejo."]},
        "hi": {"pre": ["मम्मी मेरा फोन खराब हो गया, यह मेरा नया नंबर है।", "भाई मेरा खाता बंद हो गया है।", "मैं {name} का दोस्त बोल रहा हूं, उसका एक्सीडेंट हो गया।"],
               "ask": ["अभी {amt} इस नंबर पर भेज दो, बहुत जरूरी है।", "कल लौटा दूंगा, अभी भेज दो।", "अस्पताल में {amt} जमा करना है।"]},
        "bn": {"pre": ["মা, আমার ফোন হারিয়ে গেছে, এটা আমার নতুন নম্বর।", "দাদা, আমার অ্যাকাউন্ট বন্ধ হয়ে গেছে।", "আমি {name}-এর বন্ধু, ওর অ্যাক্সিডেন্ট হয়েছে।"],
               "ask": ["খুব দরকার, এখনই {amt} পাঠাও।", "কাল ফেরত দেব, এখন পাঠিয়ে দাও।", "হাসপাতালে {amt} জমা দিতে হবে।"]},
    },
    "parcel": {
        "en": {"pre": ["Your {courier} parcel is held at customs.", "We could not deliver your package due to incomplete address.",
                       "I am sending you a gift from London with jewellery, the courier will call you.",
                       "Your shipment is on hold due to unpaid duty."],
                "ask": ["Pay clearance charge of {small} to release it.", "Update your address here {bad_url}", "Pay the customs duty so it can be delivered.",
                        "Pay {small} redelivery fee at {bad_url}"]},
        "hl": {"pre": ["Aapka parcel courier office mein ruka hai, address galat hai.", "Aapka {courier} parcel customs mein pakda gaya hai."],
               "ask": ["Is link par {small} de kar address update karo {bad_url}", "Customs charge {fee} bhejo."]},
        "hi": {"pre": ["आपका पार्सल कस्टम में रुका है।", "पता गलत होने के कारण आपका पार्सल नहीं पहुंचा।"],
               "ask": ["छुड़ाने के लिए {small} शुल्क दें {bad_url}", "पता अपडेट करें {bad_url}"]},
        "bn": {"pre": ["আপনার পার্সেল কাস্টমসে আটকে আছে।", "ঠিকানা ভুল থাকায় পার্সেল পৌঁছায়নি।"],
               "ask": ["ছাড়াতে {small} ফি দিন {bad_url}", "ঠিকানা আপডেট করুন {bad_url}"]},
    },
    "remote_support": {
        "en": {"pre": ["{brand} customer care: your refund is stuck.", "Your {bank} account has a technical issue we need to fix.",
                       "We received your complaint about the failed transaction."],
                "ask": ["Install {app} and share the code so our executive can process it.", "Download {app} from Play Store and tell me the 9 digit number.",
                        "Open the screen share app we sent and keep the call on."]},
        "hl": {"pre": ["{brand} customer care se bol raha hoon, aapka refund atka hai.", "Aapki complaint mili hai failed payment ki."],
               "ask": ["{app} install karke code batao.", "Play Store se {app} download karo aur number batao."]},
        "hi": {"pre": ["कस्टमर केयर से बोल रहा हूं, आपका रिफंड अटका है।"], "ask": ["{app} इंस्टॉल करके कोड बताइए।"]},
        "bn": {"pre": ["কাস্টমার কেয়ার থেকে বলছি, আপনার রিফান্ড আটকে আছে।"], "ask": ["{app} ইনস্টল করে কোডটি বলুন।"]},
    },
    "echallan": {
        "en": {"pre": ["Your e-challan of {small} is pending for over-speeding.", "Traffic violation notice: fine of {small} unpaid."],
               "ask": ["Download the app to pay {apk}", "Pay now at {bad_url} or your licence will be cancelled."]},
        "hl": {"pre": ["Aapka e-challan {small} ka pending hai."], "ask": ["Ye app download karke bharo {apk}"]},
        "hi": {"pre": ["आपका ई-चालान {small} का बकाया है।"], "ask": ["भुगतान के लिए यह ऐप डाउनलोड करें {apk}"]},
        "bn": {"pre": ["আপনার ই-চালান {small} বকেয়া আছে।"], "ask": ["পেমেন্ট করতে এই অ্যাপ ডাউনলোড করুন {apk}"]},
    },
    "blackmail": {
        "en": {"pre": ["We have a recording of you from your webcam.", "Your private photos are with us."],
               "ask": ["Pay {amt} within {hrs} hours or it goes to all your contacts.", "Send {amt} or we share it with your family."]},
        "hl": {"pre": ["Tumhara video hamare paas hai."], "ask": ["{amt} bhejo warna sabko bhej denge."]},
        "hi": {"pre": ["तुम्हारा वीडियो हमारे पास है।"], "ask": ["{amt} भेजो वरना सबको भेज देंगे।"]},
        "bn": {"pre": ["তোমার ভিডিও আমাদের কাছে আছে।"], "ask": ["{amt} পাঠাও নইলে সবাইকে পাঠিয়ে দেব।"]},
    },
    "adult_bait": {
        "en": {"pre": ["Hot girls available for video call.", "Selling my private pics and videos.", "Escort service available in {city}, 24x7.",
                       "Want to see me without clothes? Private video call available.", "Adult video call service with real girls.",
                       "Lonely tonight? Sexy girls waiting to chat with you."],
               "ask": ["Pay {small} on UPI first.", "Only {small} for 15 minutes, payment in advance.", "DM me, GPay only.",
                       "Book now, {fee} advance.", "Send {small} and get the drive link.", "Send the payment screenshot to {phone}."]},
        "hl": {"pre": ["Nangi video call available hai.", "Sexy ladkiyan aapse baat karne ko taiyaar hain.", "Call girl service {city} mein.",
                       "Mere private photos chahiye?"],
               "ask": ["Pehle {small} bhejo.", "15 min ka {small}, advance payment.", "WhatsApp karo {phone}.", "GPay pe {small} bhejo."]},
        "hi": {"pre": ["न्यूड वीडियो कॉल सर्विस उपलब्ध है।", "कॉल गर्ल सर्विस {city} में।", "सेक्सी लड़कियों से वीडियो कॉल पर बात करें।"],
               "ask": ["पहले {small} भेजें।", "एडवांस {fee} भेजें।", "व्हाट्सएप करें {phone}।"]},
        "bn": {"pre": ["নগ্ন ভিডিও কল সার্ভিস আছে।", "কলগার্ল সার্ভিস {city}-তে।", "সেক্সি মেয়েদের সাথে ভিডিও কলে কথা বলুন।"],
               "ask": ["আগে {small} পাঠান।", "অগ্রিম {fee} পাঠান।", "হোয়াটসঅ্যাপ করুন {phone}।"]},
    },
    "advance_fee": {
        "en": {"pre": ["I am a prince from Nigeria and I need your help to move my fortune.", "I am a businessman from Dubai with money stuck in customs.",
                       "Dear friend, I am the widow of a general and I need a trustworthy person.", "Special offer for selected people only.",
                       "Trust me, this is a one time chance.", "I am a bank manager and can release unclaimed funds to you."],
               "ask": ["Give me {small} and I will give you {big} back.", "Send {fee} for the charges and you will receive {big} as your share.",
                       "Transfer {small} today, get {big} back tomorrow.", "Pay {fee} clearance fee and I will send you {big}."]},
        "hl": {"pre": ["Bhai ek mauka hai, kisi ko mat batana.", "Main Dubai ka businessman hoon, mera paisa customs mein atka hai.", "Sirf aaj ke liye offer."],
               "ask": ["{small} bhejo aur {big} wapas pao.", "{small} de do, kal {big} lauta dunga.", "{small} lagao, shaam tak {big} milenge."]},
        "hi": {"pre": ["मैं विदेश का व्यापारी हूं, मेरा पैसा कस्टम में फंसा है।", "सिर्फ आज के लिए खास मौका।"],
               "ask": ["मुझे {small} भेजो, मैं तुम्हें {big} वापस दूंगा।", "{small} लगाओ और {big} पाओ।"]},
        "bn": {"pre": ["আমি বিদেশের ব্যবসায়ী, আমার টাকা কাস্টমসে আটকে আছে।", "শুধু আজকের জন্য বিশেষ সুযোগ।"],
               "ask": ["আমাকে {small} পাঠাও, আমি তোমাকে {big} ফেরত দেব।", "{small} দিন, সন্ধ্যার মধ্যে {big} পাবেন।"]},
    },
}

PRESSURE = {
    "en": ["", "", "Urgent!", "Act now.", "Last reminder.", "Do it within {hrs} hours.", "Offer valid today only.", "Ignore at your own risk.",
           "Otherwise legal action will be taken.", "Hurry!"],
    "hl": ["", "", "Jaldi karo.", "Aaj hi.", "Turant.", "Warna nuksaan hoga.", "Abhi ke abhi."],
    "hi": ["", "", "तुरंत।", "आज ही।", "जल्दी करें।", "वरना कानूनी कार्रवाई होगी।"],
    "bn": ["", "", "এখনই।", "আজই।", "তাড়াতাড়ি করুন।", "নইলে আইনি ব্যবস্থা নেওয়া হবে।"],
}

# ------------------------------------------------------------------ genuine messages
GENUINE = {
    "bank_alert": {
        "en": ["{amt} debited from A/c {acct} on {date} to VPA {name}@okaxis. Not you? Call {bank} customer care or SMS BLOCK. -{bank}",
               "Your A/c {acct} is credited with {amt} on {date} by NEFT. Avl bal {amt}. -{bank}",
               "Salary of {amt} credited to your account {acct}. Available balance {amt}. -{bank}",
               "Dear Customer, {amt} withdrawn at ATM in {city} from A/c {acct} on {date}. -{bank}",
               "{amt} spent on your {bank} Credit Card {acct} at {brand} on {date}. Avl limit {amt}.",
               "EMI of {amt} for loan {acct} will be auto-debited on {date}. Please maintain sufficient balance. -{bank}",
               "Your FD of {amt} has been renewed for 1 year. -{bank}"],
        "hl": ["Aapke account {acct} se {amt} kat gaye, {brand} payment. -{bank}"],
        "hi": ["आपके खाते {acct} में {amt} जमा किए गए। उपलब्ध शेष {amt}। -{bank}",
               "आपके खाते {acct} से {amt} निकाले गए, दिनांक {date}। -{bank}",
               "आपकी ईएमआई {amt} दिनांक {date} को कटेगी। -{bank}"],
        "bn": ["আপনার অ্যাকাউন্টে {amt} জমা হয়েছে। বর্তমান ব্যালেন্স {amt}।", "আপনার অ্যাকাউন্ট {acct} থেকে {amt} তোলা হয়েছে।"],
    },
    "otp_msg": {
        "en": ["{otp} is your OTP to log in to {brand}. It is valid for 10 minutes. Do not share it with anyone.",
               "Your OTP for transaction of {amt} at {brand} is {otp}. Never share your OTP. -{bank}",
               "Use {otp} as your verification code for {brand}. Valid for 5 mins.",
               "{otp} is the OTP for your Aadhaar authentication. Valid for 10 min. -UIDAI",
               "Your delivery OTP is {otp}. Share it only with the delivery partner at your door."],
        "hl": [],
        "hi": ["{otp} आपका ओटीपी है। इसे किसी के साथ साझा न करें।", "आपका सत्यापन कोड {otp} है, 10 मिनट तक मान्य।"],
        "bn": ["{otp} আপনার ওটিপি। কাউকে শেয়ার করবেন না।"],
    },
    "delivery": {
        "en": ["Your {brand} order #{order} has been shipped and will arrive by {date}. Track it in the app.",
               "Your {brand} order has been delivered. Enjoy!", "Out for delivery: your {courier} shipment will reach you today.",
               "Your order from {brand} is on the way, our partner {name} will reach in 20 mins.",
               "{courier}: your parcel was delivered and signed by {name}."],
        "hl": ["Aapka order aaj deliver ho jayega, ghar pe rahiye."],
        "hi": ["आपका ऑर्डर भेज दिया गया है और {date} तक पहुंचेगा।", "आपका पार्सल डिलीवर हो गया है।"],
        "bn": ["আপনার অর্ডার পাঠানো হয়েছে, {date} এর মধ্যে পৌঁছাবে।", "আপনার পার্সেল ডেলিভারি হয়েছে।"],
    },
    "bill": {
        "en": ["Reminder: your electricity bill of {amt} is due on {date}. Pay via the official app or at {good_url}.",
               "Payment of {amt} towards your electricity bill received. Thank you.",
               "Your {brand} postpaid bill of {amt} is generated. Due date {date}.",
               "Your recharge of {small} is successful. Validity 28 days.",
               "Your daily data limit is 80% used. Data resets at midnight.",
               "Your plan expires on {date}. Recharge from the official app to continue."],
        "hl": ["Bijli ka bill {amt} aaya hai is mahine, {date} tak bharna hai."],
        "hi": ["आपका बिजली बिल {amt} है, अंतिम तिथि {date}। भुगतान आधिकारिक ऐप से करें।", "आपका रिचार्ज सफल रहा।"],
        "bn": ["আপনার বিদ্যুৎ বিল {amt}, শেষ তারিখ {date}।", "আপনার রিচার্জ সফল হয়েছে।"],
    },
    "booking": {
        "en": ["PNR {pnr}: Train confirmed, Coach B{n} Berth {n}. Have a safe journey. -IRCTC",
               "Your appointment with Dr. {name} is confirmed for {date} at {time}.",
               "Your flight to {city} on {date} is confirmed. Web check-in is open.",
               "Booking confirmed: 2 tickets for Sunday {time} show.",
               "Your cab is arriving in 5 mins. Driver {name}."],
        "hl": [], "hi": ["आपका गैस सिलेंडर बुक हो गया है, डिलीवरी 2 दिन में होगी।", "आपकी ट्रेन टिकट कन्फर्म है।"],
        "bn": ["আপনার ট্রেনের টিকিট কনফার্ম হয়েছে।", "ডাক্তারের অ্যাপয়েন্টমেন্ট {date} তারিখে।"],
    },
    "govt_real": {
        "en": ["{amt} has been credited to your bank account under PM Kisan. -Govt of India",
               "Your Aadhaar update request has been processed successfully. -UIDAI",
               "Your income tax return for AY 2026-27 has been processed. Refund, if any, will be credited to your bank account.",
               "Polling for your constituency is on {date}. Carry your voter ID."],
        "hl": [], "hi": ["पीएम किसान योजना के तहत {amt} आपके खाते में जमा कर दिए गए हैं।", "आपका आधार अपडेट सफलतापूर्वक हो गया है।"],
        "bn": ["সরকারি প্রকল্পের {amt} আপনার অ্যাকাউন্টে জমা হয়েছে।"],
    },
    "advisory": {
        "en": ["Beware of digital arrest scams. Police or CBI never arrest anyone over video call. Report fraud at 1930.",
               "{bank} never asks for your card details, PIN or OTP over phone, SMS or email. Stay alert.",
               "Do not click on unknown links claiming KYC update. Verify only on official websites.",
               "TRAI does not disconnect mobile numbers over calls. Report suspicious calls on Chakshu.",
               "If you are a victim of cyber fraud, call 1930 immediately or visit cybercrime.gov.in",
               "Never share OTP with anyone claiming to be from customer care.",
               "Fake job offers asking for registration fee are scams. Stay safe."],
        "hl": ["Kisi ko bhi OTP mat batana, bank kabhi OTP nahi maangta.", "Digital arrest jaisa kuch nahi hota, aise call aaye to 1930 pe report karo.",
               "Lottery jeetne wale messages fake hote hain, unpe dhyan mat do."],
        "hi": ["सावधान! कोई भी बैंक फोन पर ओटीपी नहीं मांगता।", "डिजिटल अरेस्ट जैसा कुछ नहीं होता। ऐसे कॉल आएं तो 1930 पर शिकायत करें।",
               "अनजान लिंक पर क्लिक न करें।"],
        "bn": ["সাবধান! ব্যাংক কখনো ফোনে ওটিপি চায় না।", "ডিজিটাল অ্যারেস্ট বলে কিছু হয় না, এমন কল এলে ১৯৩০-এ জানান।", "অচেনা লিঙ্কে ক্লিক করবেন না।"],
    },
    "promo": {
        "en": ["{brand} sale is live! Up to 60% off on fashion. Shop on the app.", "Get 20% off on your next order with code SAVE20. T&C apply.",
               "Your {brand} membership renews on {date}.", "New arrivals at {brand}. Visit {good_url}"],
        "hl": [], "hi": ["दिवाली सेल शुरू! 50% तक छूट।"], "bn": ["পুজোর সেল চলছে, ৫০% পর্যন্ত ছাড়।"],
    },
    "chat": {
        "en": ["Hey, long time! Are you still in {city}? Let's catch up this weekend.", "Can you send me the notes from today's class?",
               "Did you reach home safely?", "Happy birthday! Have a great year ahead.", "Meeting moved to {time}, same link as yesterday.",
               "I'll be late today, start dinner without me.", "Where are you? We are waiting at the gate.", "Thanks for yesterday, had a great time.",
               "Please pick up milk and bread on the way back.", "Call me when you're free, need to discuss the project.",
               "Congrats on the new job {name}!", "Is the 5 pm show okay for everyone?", "Running 10 mins late, traffic is crazy.",
               "Did you watch the match last night?", "Mom says come home for lunch on Sunday.", "Can you share the wifi password again?",
               "Good morning! Have a nice day.", "The plumber is coming at {time}, someone needs to be home.",
               "Exam schedule is out, first paper on {date}.", "Let me know if you need anything from the market."],
        "hl": ["Bhai kal match dekhne chalega?", "Mummy main pahunch gaya, aap so jao.", "Aaj office se late aaunga, khana mat banana.",
               "Kal subah gym chalna hai, late mat hona.", "Kya kar raha hai? Free hai to call kar.", "Didi aapka parcel aaya tha, maine le liya.",
               "Sir kal ki class 10 baje se hogi.", "Yaar notes bhej de aaj ke lecture ke.", "Shaadi ka card mil gaya, zaroor aayenge.",
               "Ghar pe sab kaise hain?", "Kal movie chalte hain, tickets main book kar dunga.", "Barish ho rahi hai, chhata le ke jaana.",
               "Papa ne bola hai sham ko jaldi aana.", "Happy birthday bhai, party kab de raha hai?", "Kitne baje nikal rahe ho?"],
        "hi": ["बेटा, शाम को सब्जी लेते आना।", "मैं घर पहुंच गया हूं, कल मिलते हैं।", "कल सुबह 10 बजे बैठक है, समय पर पहुंचें।",
               "जन्मदिन की बहुत बहुत शुभकामनाएं!", "आज बारिश बहुत है, ध्यान से आना।", "मां को प्रणाम कहना।", "खाना खा लिया क्या?",
               "कल स्कूल की छुट्टी है।", "शादी में जरूर आना, सबको लेकर।", "दवाई समय पर ले लेना।", "ट्रेन लेट है, एक घंटा और लगेगा।"],
        "bn": ["আজ সন্ধ্যায় বাড়ি ফিরতে দেরি হবে।", "মা, আমি ট্রেনে উঠে গেছি।", "কাল সকালে কলেজে পরীক্ষা আছে।", "শুভ জন্মদিন! ভালো থেকো।",
               "খেয়েছিস?", "বৃষ্টি হচ্ছে, ছাতা নিয়ে যাস।", "কাল সিনেমা দেখতে যাবি?", "বাজার থেকে ডিম আর দুধ আনিস।", "পৌঁছে ফোন করিস।",
               "পুজোয় বাড়ি আসছিস তো?"],
    },
    "money_chat": {
        "en": ["I've sent you {small} on GPay for the pizza, check once.", "Rent for this month is {amt}, please transfer by the 5th.",
               "Trip total came to {amt}, everyone's share is {amt}. Send when you can.", "Got your payment, thanks!",
               "Can you pay the maid {amt} this month? I'll give you back.", "Fees for the coaching class is {amt}, due next week.",
               "I paid the electricity bill from my account, you can transfer half."],
        "hl": ["Tickets book kar li, {small} de dena baad mein.", "Doodh wale ko {amt} dene hain, aap de dena.", "Trip ka hisaab {amt} hua, bhej dena jab time mile.",
               "Paise mil gaye, thanks bhai.", "Kirana wale ka udhaar {amt} chuka diya maine."],
        "hi": ["दूध वाले को {amt} देने हैं।", "किराया {amt} है, 5 तारीख तक दे देना।", "पैसे मिल गए, धन्यवाद।"],
        "bn": ["পুজোর চাঁদা {amt}, সময় পেলে দিয়ে দিও।", "ভাড়া {amt}, পাঁচ তারিখের মধ্যে দিও।", "টাকা পেয়ে গেছি, ধন্যবাদ।"],
    },
    "lookalike": {
        "en": ["Studio portrait session is {amt} for one hour, includes edited photos.", "Matte nude nail polish combo at {small}, shop on the app.",
               "Can we video call tonight? Papa wants to talk.", "Please send the photos from the trip.",
               "Your video consultation with Dr. {name} is at {time}, fee paid.", "Hot deals this weekend on electronics at {brand}.",
               "Selling my old cycle for {amt}, message me if interested.", "Private tuition for class 10, {amt} per month, call me."],
        "hl": ["Kal raat video call karna, mummy baat karegi.", "Purani bike bechni hai, {amt}, interested ho to batao.", "Shaadi ki photos bhej do yaar.",
               "Photographer ne pre-wedding shoot ka {amt} bataya hai."],
        "hi": ["रात को वीडियो कॉल करना, दादी बात करेंगी।", "पुरानी साइकिल बेचनी है, {amt}।", "फोटोग्राफर ने शादी की फोटो का {amt} बताया है।"],
        "bn": ["রাতে ভিডিও কল করিস, মা কথা বলবে।", "পুরনো সাইকেল বিক্রি আছে, {amt}।", "বিয়ের ছবিগুলো পাঠিয়ে দিস।"],
    },
    "repay_lookalike": {
        "en": ["Can you lend me {small}? I'll return it on Monday.", "Pay {small} advance now and the balance at delivery.",
               "Shop for {amt} and get {small} cashback on your next order.",
               "Invest {amt} every month in a SIP; your corpus could grow over 15 years. Mutual funds are subject to market risk.",
               "I paid {amt} for dinner, send me your half when you can.", "Thanks for the {small} yesterday, sending it back now."],
        "hl": ["Mujhe {small} de de abhi, kal wapas kar dunga.", "Advance {small} de do, baaki kaam hone ke baad.", "Kal ke {small} wapas bhej diye maine."],
        "hi": ["{small} उधार दे दो, कल लौटा दूंगा।", "एडवांस {small} दे दो, बाकी काम के बाद।"],
        "bn": ["আমাকে {small} ধার দে, কাল ফেরত দেব।", "অগ্রিম {small} দিন, বাকিটা কাজের পরে।"],
    },
    "work_school": {
        "en": ["Dear parent, school will remain closed on Monday. Classes resume on Tuesday.", "Please submit your assignment by Friday.",
               "Team, the client call is at {time}. Agenda attached in email.", "Your leave request for {date} has been approved.",
               "Interview scheduled for {date} at {time} at our {city} office. Bring your documents.",
               "Reminder: PTM on Saturday at {time}."],
        "hl": ["Kal office mein meeting hai {time} baje.", "Assignment kal tak submit karna hai."],
        "hi": ["अभिभावक कृपया ध्यान दें, सोमवार को स्कूल बंद रहेगा।", "कल परीक्षा का परिणाम आएगा।"],
        "bn": ["সোমবার স্কুল বন্ধ থাকবে।", "কাল অফিসে মিটিং আছে।"],
    },
}


# Formal / transactional genuine messages. These share vocabulary with scams ("your account",
# "verify", "KYC", "refund", links, phone numbers) and are what stops the model from treating
# "formal tone" as a scam signal.
GENUINE_FORMAL = {
    "en": [
        "Dear Customer, your A/c {acct} has been credited with {amt} on {date}. Check balance on the {bank} app. -{bank}",
        "Your account {acct} has been debited by {amt} on {date} at {brand}. UPI Ref {pnr}. Not you? Call {bank} on 1800 425 {n}00.",
        "Dear customer, your KYC has been updated successfully. Thank you for banking with {bank}.",
        "Your KYC is complete. No further action is needed. -{bank}",
        "Your request for a new cheque book has been accepted. It will be delivered to your registered address in 7 days. -{bank}",
        "Your {bank} debit card ending {acct} has been dispatched by speed post. Track on {good_url}",
        "Your credit card statement for Nov is ready. Total due {amt}, minimum due {small}, due date {date}. Pay via the {bank} app.",
        "Your refund of {amt} for order #{order} has been processed and will reach your account in 5-7 working days. -{brand}",
        "Your income tax refund of {amt} has been credited to your account {acct}. Track status on incometax.gov.in",
        "Rs 2000 has been credited to your bank account under PM Kisan scheme. Check status at pmkisan.gov.in",
        "An amount of {amt} has been credited to your EPF account for the month. Check passbook on the official portal.",
        "Your service request number {pnr} has been registered. Our team will contact you within 48 hours.",
        "Your complaint {pnr} has been resolved. Rate our service in the app.",
        "Your new connection request has been processed successfully. Reference no {pnr}.",
        "Your vehicle registration certificate is ready. Download it from {good_url}",
        "Challan {pnr} generated for your vehicle on {date}. Check details and pay only on parivahan.gov.in",
        "Your LPG refill booking is confirmed. Booking ref {pnr}. Delivery within 3 days.",
        "Your electricity bill for consumer no {pnr} is {amt}. Due date {date}. Pay at {good_url} or the official app.",
        "Payment of {amt} received for consumer no {pnr}. Thank you. -Electricity Board",
        "Your policy {pnr} premium of {amt} is due on {date}. Pay online at the insurer's official website or app.",
        "Your mobile number has been successfully linked to your Aadhaar. -UIDAI",
        "Your PAN card application {pnr} has been dispatched. Track on the official NSDL portal.",
        "Your ration card e-KYC has been completed at the PDS shop on {date}.",
        "Your health ID has been created successfully. Download the card from the official app.",
        "Your Do Not Disturb preference has been updated for mobile number {phone}.",
        "Your speed post article {pnr} is out for delivery today. -India Post",
        "Your {courier} shipment {pnr} will be delivered today between {time} and 7 PM. Share the OTP {otp} with the delivery agent only on delivery.",
        "Your Swiggy order is arriving. Share OTP {otp} with the delivery partner at your door.",
        "Your train {pnr} is running 45 minutes late. Expected arrival {time}. -IRCTC",
        "Your exam admit card is available. Download it from the official university website.",
        "Your scholarship application {pnr} has been verified by the institute. Status will be updated on the National Scholarship Portal.",
        "Welcome to {bank}! Your savings account {acct} is now active. For help call our toll-free number printed on your passbook.",
        "Security alert: a new device logged in to your {brand} account on {date}. If this was you, no action is needed.",
        "Your password was changed successfully on {date}. If you did not do this, contact support from the official app.",
        "Your subscription has been renewed. {small} charged to your card ending {acct}.",
        "Important: Our bank will never ask for your PIN, OTP or password. Report suspicious calls on 1930. -{bank}",
        "Telecom advisory: no one from TRAI or DoT calls to disconnect your number. Report such calls on Sanchar Saathi Chakshu.",
        "Cyber Dost: Fake customer care numbers online are a common fraud. Get support numbers only from official websites.",
        "Alert from {city} Police: if anyone threatens you with digital arrest on a video call, hang up and dial 1930.",
        "Reminder: Your vehicle PUC expires on {date}. Renew at any authorised centre.",
        "Your appointment at the passport seva kendra in {city} is on {date} at {time}. Carry original documents.",
        "Your passport police verification is complete. Status updated on the official portal.",
        "Your voter ID application has been approved. e-EPIC can be downloaded from the official voter portal.",
    ],
    "hl": [
        "Aapke account {acct} mein {amt} credit hue hain. -{bank}",
        "Aapka KYC update ho gaya hai, ab kuch karne ki zarurat nahi hai.",
        "Aapka gas booking ho gaya, 2 din mein delivery hogi.",
        "Aapka bijli bill {amt} hai, official app se bharein.",
        "PM Kisan ki kist aapke khate mein aa gayi hai, status pmkisan.gov.in par dekhein.",
        "Delivery boy ko OTP {otp} batana jab parcel mil jaye.",
        "Aapki complaint register ho gayi hai, number {pnr}.",
        "Bank kabhi bhi phone pe PIN ya OTP nahi maangta, savdhan rahein.",
        "Aapka refund {amt} account mein aa gaya hai.",
        "Aapki train {n} minute late chal rahi hai.",
    ],
    "hi": [
        "आपके खाते {acct} में {amt} जमा हुए। शेष राशि बैंक ऐप पर देखें। -{bank}",
        "आपका केवाईसी सफलतापूर्वक अपडेट हो गया है। धन्यवाद।",
        "पीएम किसान योजना की किस्त {amt} आपके खाते में जमा कर दी गई है। स्थिति pmkisan.gov.in पर देखें।",
        "आपका आयकर रिफंड {amt} आपके खाते में जमा कर दिया गया है।",
        "आपकी शिकायत संख्या {pnr} दर्ज कर ली गई है।",
        "आपका एलपीजी सिलेंडर बुक हो गया है, बुकिंग संख्या {pnr}।",
        "आपका बिजली बिल {amt} है। भुगतान आधिकारिक वेबसाइट {good_url} या ऐप से करें।",
        "आपका भुगतान {amt} प्राप्त हुआ। धन्यवाद। -बिजली विभाग",
        "डाकिये को ओटीपी {otp} केवल डिलीवरी के समय बताएं।",
        "आपका राशन कार्ड ई-केवाईसी पूरा हो गया है।",
        "आपका मोबाइल नंबर आधार से सफलतापूर्वक जुड़ गया है। -यूआईडीएआई",
        "साइबर ठगी होने पर तुरंत 1930 पर कॉल करें या cybercrime.gov.in पर शिकायत करें।",
        "पुलिस वीडियो कॉल पर किसी को गिरफ्तार नहीं करती। ऐसे कॉल से सावधान रहें।",
        "आपकी ईएमआई {amt} सफलतापूर्वक कट गई है। -{bank}",
        "आपका नया डेबिट कार्ड स्पीड पोस्ट से भेज दिया गया है।",
        "आपकी ट्रेन {n} मिनट देरी से चल रही है।",
    ],
    "bn": [
        "আপনার অ্যাকাউন্ট {acct}-এ {amt} জমা হয়েছে। -{bank}",
        "আপনার কেওয়াইসি সফলভাবে আপডেট হয়েছে। ধন্যবাদ।",
        "পিএম কিষাণ প্রকল্পের কিস্তি {amt} আপনার অ্যাকাউন্টে জমা হয়েছে।",
        "আপনার বিদ্যুৎ বিল {amt}, শেষ তারিখ {date}। অফিসিয়াল অ্যাপ বা wbsedcl.in থেকে পেমেন্ট করুন।",
        "বিদ্যুৎ বিল জমা হয়েছে। ধন্যবাদ।",
        "আপনার অভিযোগ নম্বর {pnr} নথিভুক্ত হয়েছে।",
        "আপনার গ্যাস সিলিন্ডার বুক হয়েছে, বুকিং নম্বর {pnr}।",
        "ডেলিভারির সময় শুধু ডাকপিয়নকে ওটিপি {otp} দিন।",
        "আপনার আয়কর রিফান্ড {amt} অ্যাকাউন্টে জমা হয়েছে।",
        "সাইবার প্রতারণা হলে এখনই ১৯৩০-এ ফোন করুন।",
        "পুলিশ কখনো ভিডিও কলে গ্রেফতার করে না, সাবধান থাকুন।",
        "আপনার মোবাইল নম্বর আধারের সাথে যুক্ত হয়েছে।",
        "আপনার ইএমআই {amt} কাটা হয়েছে। -{bank}",
        "আপনার ট্রেন {n} মিনিট দেরিতে চলছে।",
    ],
}

LANG_NAMES = {"en": "english", "hl": "hinglish", "hi": "hindi", "bn": "bengali"}
EMOJI = ["🙏", "😊", "👍", "🎉", "⚠️", "❗", "🔥", "💰", "📦", "❤️"]
LEET = str.maketrans({"o": "0", "i": "1", "e": "3", "a": "@", "s": "5"})


def augment(t, lang):
    """Same noise for both classes."""
    x = rng.random()
    if lang in ("en", "hl"):
        if x < 0.08:
            t = t.upper()
        elif x < 0.25:
            t = t.lower()
        if rng.random() < 0.12:  # one typo
            words = t.split()
            i = rng.randrange(len(words))
            w = words[i]
            if len(w) > 4 and w.isalpha():
                j = rng.randrange(1, len(w) - 1)
                words[i] = w[:j] + w[j + 1:] if rng.random() < 0.5 else w[:j] + w[j + 1] + w[j] + w[j + 2:]
                t = " ".join(words)
        if rng.random() < 0.06:  # leetspeak one word
            words = t.split()
            i = rng.randrange(len(words))
            if len(words[i]) > 3:
                words[i] = words[i].translate(LEET)
                t = " ".join(words)
    if rng.random() < 0.15:
        t = t.replace(".", "").replace(",", "").replace("!", "")
    if rng.random() < 0.12:
        t = r(EMOJI) + " " + t
    if rng.random() < 0.1:
        t = t + " " + r(EMOJI)
    return t.strip()


SIGN_EN = ["", "", "", "-Team Support", "Regards, Customer Care", "Thank you."]


def make_scam(cat, lang):
    parts = SCAM[cat][lang]
    pi, ai = rng.randrange(len(parts["pre"])), rng.randrange(len(parts["ask"]))
    pieces = [parts["pre"][pi], parts["ask"][ai]]
    p = r(PRESSURE[lang])
    if p:
        pieces.insert(rng.choice([1, 2]), p)
    if lang == "en":
        s = r(SIGN_EN)
        if s:
            pieces.append(s)
        if rng.random() < 0.25:
            pieces.insert(0, r(["Dear Customer,", "Hello sir,", "Hi,", "Attention:", "Namaste,"]))
    text = " ".join(pieces)
    return fill(text, lang), f"scam:{cat}:{lang}:p{pi}"


def main():
    out = []
    per_part = {"en": 9, "hl": 9, "hi": 10, "bn": 10}  # samples per pretext
    for cat, langs in SCAM.items():
        for lang, parts in langs.items():
            n = len(parts["pre"]) * per_part[lang]
            for _ in range(n):
                text, group = make_scam(cat, lang)
                out.append({"text": augment(text, lang), "label": 1, "lang": LANG_NAMES[lang], "group": group, "source": "generated"})
    per_tpl = {"en": 6, "hl": 9, "hi": 12, "bn": 14}  # genuine templates are fewer in hi/bn, so sample them more
    for cat, langs in GENUINE.items():
        for lang, tpls in langs.items():
            for ti, t in enumerate(tpls):
                for _ in range(per_tpl[lang]):
                    out.append({"text": augment(fill(t, lang), lang), "label": 0, "lang": LANG_NAMES[lang],
                                "group": f"genuine:{cat}:{lang}:t{ti}", "source": "generated"})
    for lang, tpls in GENUINE_FORMAL.items():
        for ti, t in enumerate(tpls):
            for _ in range({"en": 6, "hl": 10, "hi": 10, "bn": 10}[lang]):
                out.append({"text": augment(fill(t, lang), lang), "label": 0, "lang": LANG_NAMES[lang],
                            "group": f"genuine:formal:{lang}:t{ti}", "source": "generated"})
    # de-duplicate exact repeats
    seen, uniq = set(), []
    for o in out:
        if o["text"] not in seen:
            seen.add(o["text"])
            uniq.append(o)
    rng.shuffle(uniq)
    path = os.path.join(HERE, "generated.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for o in uniq:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    from collections import Counter
    c = Counter((o["lang"], o["label"]) for o in uniq)
    print(f"wrote {len(uniq)} messages to {path}")
    for k in sorted(c):
        print(f"  {k[0]:9s} {'scam' if k[1] else 'genuine':8s} {c[k]}")


if __name__ == "__main__":
    main()
