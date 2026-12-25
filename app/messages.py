"""Every sentence the agent can send. Fixed text only, so it can never invent a refund or discount."""
import re

SLOTS = {"en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
         "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
         "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
         "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"}}

# key: (English, Hinglish, Hindi, Tamil)
T = {
 "hello": ("Hi {name}, we could not deliver your {brand} order ({awb}).",
           "Namaste {name}, aapka {brand} order ({awb}) deliver nahi ho paya.",
           "नमस्ते {name}, आपका {brand} ऑर्डर ({awb}) डिलीवर नहीं हो पाया।",
           "வணக்கம் {name}, உங்கள் {brand} ஆர்டரை ({awb}) டெலிவரி செய்ய முடியவில்லை."),
 "CUSTOMER_NOT_REACHABLE": ("We could not reach you. Which day and time suits you?", "Aapse contact nahi ho paya. Kis din aur kis time bhejein?",
           "आपसे संपर्क नहीं हो पाया। किस दिन और किस समय भेजें?", "உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எந்த நேரம் அனுப்பலாம்?"),
 "FUTURE_DELIVERY_REQUESTED": ("We heard you want it later. Which day and time?", "Aapne baad mein maanga tha. Kis din aur kis time bhejein?",
           "आपने बाद में मँगाया था। किस दिन और किस समय भेजें?", "பின்னர் கேட்டிருந்தீர்கள். எந்த நாள், எந்த நேரம் அனுப்பலாம்?"),
 "ADDRESS_ISSUE": ("The courier had a problem with your address. Please send the house number, a landmark and the pincode.",
           "Courier ko address mein dikkat hui. Ghar ka number, landmark aur pincode bhejiye.",
           "कूरियर को पते में दिक्कत हुई। कृपया घर का नंबर, लैंडमार्क और पिनकोड भेजें।",
           "முகவரியில் சிக்கல் இருந்தது. வீட்டு எண், அடையாளக் குறி, பின்கோடு அனுப்புங்கள்."),
 "CUSTOMER_REFUSED": ("Our record says the order was not accepted. Do you still want it?", "Humare record mein order accept nahi hua. Kya aapko abhi chahiye?",
           "हमारे रिकॉर्ड में ऑर्डर स्वीकार नहीं हुआ। क्या आपको अब भी चाहिए?", "ஆர்டர் ஏற்கப்படவில்லை என்று பதிவு உள்ளது. உங்களுக்கு இன்னும் வேண்டுமா?"),
 "COD_NOT_READY": ("Cash was not ready. You can pay online, or choose a new day and time.", "Cash ready nahi tha. Online pay karein, ya naya din aur time batayein.",
           "कैश तैयार नहीं था। ऑनलाइन भुगतान करें, या नया दिन और समय बताएँ।", "பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்தலாம், அல்லது புதிய நாள், நேரம் சொல்லுங்கள்."),
 "confirm_reattempt": ("Deliver on {date}, {slot}. Is that right?", "{date}, {slot} ko delivery. Sahi hai?",
           "{date}, {slot} को डिलीवरी। क्या यह सही है?", "{date}, {slot} டெலிவரி. சரியா?"),
 "confirm_address": ("New address: {address}. Is that right?", "Naya address: {address}. Sahi hai?", "नया पता: {address}। क्या यह सही है?", "புதிய முகவரி: {address}. சரியா?"),
 "confirm_prepaid": ("Switch to online payment? A payment link will be sent.", "Online payment kar dein? Payment link aayega.",
           "ऑनलाइन भुगतान कर दें? पेमेंट लिंक आएगा।", "ஆன்லைன் கட்டணமாக மாற்றலாமா? பணம் செலுத்தும் இணைப்பு வரும்."),
 "confirm_rto": ("Return this order to the seller. Are you sure?", "Order seller ko wapas bhej dein. Pakka?",
           "ऑर्डर विक्रेता को वापस भेज दें। पक्का?", "ஆர்டரை விற்பனையாளருக்குத் திருப்பி அனுப்பலாமா?"),
 "done": ("Done. Your request is saved. Thank you!", "Ho gaya. Aapki request save ho gayi. Dhanyavaad!", "हो गया। आपका अनुरोध दर्ज हो गया। धन्यवाद!", "முடிந்தது. உங்கள் கோரிக்கை பதிவானது. நன்றி!"),
 "ask_slot": ("Which day and time: morning, afternoon or evening?", "Kis din, aur subah, dopahar ya shaam?", "किस दिन, और सुबह, दोपहर या शाम?", "எந்த நாள்? காலை, மதியம், மாலை?"),
 "sunday": ("We do not deliver on Sunday. Which other day?", "Sunday ko delivery nahi hoti. Koi aur din?", "रविवार को डिलीवरी नहीं होती। कोई और दिन?", "ஞாயிறு டெலிவரி இல்லை. வேறு எந்த நாள்?"),
 "bad_date": ("We can deliver from today up to 3 days ahead. Which day?", "Aaj se 3 din tak delivery ho sakti hai. Kaunsa din?", "आज से 3 दिन तक डिलीवरी हो सकती है। कौन सा दिन?", "இன்று முதல் 3 நாட்களுக்குள் டெலிவரி. எந்த நாள்?"),
 "bad_pin": ("That pincode does not work. Please send the correct 6 digit pincode.", "Yeh pincode sahi nahi hai. Sahi 6 digit pincode bhejiye.",
           "यह पिनकोड सही नहीं है। सही 6 अंकों का पिनकोड भेजें।", "இந்த பின்கோடு சரியில்லை. சரியான 6 இலக்க பின்கோடு அனுப்புங்கள்."),
 "no_promise": ("I cannot offer discounts or refunds. I can arrange another delivery, or a return.", "Discount ya refund nahi de sakte. Dobara delivery ya return kar sakte hain.",
           "छूट या रिफंड नहीं दे सकते। दोबारा डिलीवरी या वापसी कर सकते हैं।", "தள்ளுபடியோ பணத்தைத் திருப்பித் தருவதோ இயலாது. மறு டெலிவரி அல்லது திருப்பி அனுப்பலாம்."),
 "close": ("Sorry for the trouble. You can contact our support team.", "Pareshani ke liye sorry. Aap support team se baat kar sakte hain.",
           "परेशानी के लिए माफ़ी। आप सपोर्ट टीम से बात कर सकते हैं।", "சிரமத்திற்கு மன்னிக்கவும். எங்கள் உதவிக் குழுவைத் தொடர்பு கொள்ளலாம்."),
 "opted_out": ("You will not get any more messages.", "Ab aapko message nahi aayenge.", "अब आपको संदेश नहीं आएँगे।", "இனி உங்களுக்கு செய்திகள் வராது."),
 "redirect": ("Sorry, I did not understand. You can write: tomorrow evening, your correct address, pay online, or return.",
              "Sorry, samajh nahi aaya. Aap likh sakte hain: kal shaam, sahi address, online payment, ya return.",
              "माफ़ कीजिए, समझ नहीं आया। आप लिख सकते हैं: कल शाम, सही पता, ऑनलाइन भुगतान, या वापसी।",
              "மன்னிக்கவும், புரியவில்லை. நாளை மாலை, சரியான முகவரி, ஆன்லைன் கட்டணம் அல்லது திருப்பம் என்று எழுதலாம்."),
 "who": ("I am the automated delivery assistant for your {brand} order ({awb}). I will never ask for an OTP or card details.",
         "Main aapke {brand} order ({awb}) ka automated delivery assistant hoon. OTP ya card details kabhi nahi maangte.",
         "मैं आपके {brand} ऑर्डर ({awb}) का स्वचालित डिलीवरी सहायक हूँ। हम OTP या कार्ड विवरण कभी नहीं माँगते।",
         "நான் உங்கள் {brand} ஆர்டரின் ({awb}) தானியங்கி டெலிவரி உதவியாளர். OTP அல்லது அட்டை விவரங்கள் கேட்கமாட்டோம்."),
 "saving": ("We have your request but it is not saved yet. We are still trying.", "Aapki request mil gayi, abhi save nahi hui. Hum koshish kar rahe hain.",
           "आपका अनुरोध मिल गया, अभी दर्ज नहीं हुआ। हम कोशिश कर रहे हैं।", "உங்கள் கோரிக்கை கிடைத்தது, இன்னும் பதிவாகவில்லை. முயற்சி செய்கிறோம்."),
 "ask_yes_no": ("I still need your answer: YES to confirm, or NO to choose something else.", "Confirm karne ke liye YES likhiye, ya kuch aur chunne ke liye NO.",
           "पक्का करने के लिए हाँ लिखें, या कुछ और चुनने के लिए नहीं।", "உறுதிப்படுத்த ஆம், வேறு தேர்வுக்கு இல்லை என்று எழுதுங்கள்."),
 "options": ("Okay, nothing has changed. You can choose a new delivery day, correct your address, pay online or return the order.",
             "Theek hai, kuch nahi badla. Naya delivery din, address sudhaar, online payment ya return chun sakte hain.",
             "ठीक है, कुछ नहीं बदला। आप नया दिन, पता सुधार, ऑनलाइन भुगतान या वापसी चुन सकते हैं।",
             "சரி, எதுவும் மாறவில்லை. புதிய நாள், முகவரி திருத்தம், ஆன்லைன் கட்டணம் அல்லது திருப்பம் தேர்வு செய்யலாம்."),
 "pay_later": ("I cannot arrange payment after delivery. You can pay online now, or choose a day when you will have cash.",
               "Delivery ke baad payment nahi ho sakta. Abhi online pay karein, ya woh din batayein jab cash ho.",
               "डिलीवरी के बाद भुगतान नहीं हो सकता। अभी ऑनलाइन भुगतान करें, या वह दिन बताएँ जब कैश हो।",
               "டெலிவரிக்குப் பிறகு பணம் செலுத்த இயலாது. இப்போது ஆன்லைனில் செலுத்தலாம், அல்லது பணம் இருக்கும் நாளைச் சொல்லுங்கள்."),
 "ask_day": ("Noted: {slot}. Which day: today, tomorrow or the day after?", "{slot} note kar liya. Kis din: aaj, kal ya parso?",
             "{slot} नोट कर लिया। किस दिन: आज, कल या परसों?", "{slot} குறித்துக்கொண்டேன். எந்த நாள்: இன்று, நாளை, அல்லது நாளை மறுநாள்?"),
 "ask_time": ("Which time: morning, afternoon or evening?", "Kis time: subah, dopahar ya shaam?", "किस समय: सुबह, दोपहर या शाम?", "எந்த நேரம்: காலை, மதியம் அல்லது மாலை?"),
 "handoff": ("Our team will follow up with you.", "Humari team aapse baat karegi.", "हमारी टीम आपसे संपर्क करेगी।", "எங்கள் குழு உங்களைத் தொடர்பு கொள்ளும்."),
 "reminder": ("Reminder: your order is waiting. Please reply.", "Reminder: aapka order ruka hua hai. Reply kijiye.", "रिमाइंडर: आपका ऑर्डर रुका हुआ है। कृपया जवाब दें।", "நினைவூட்டல்: உங்கள் ஆர்டர் காத்திருக்கிறது. பதில் அனுப்புங்கள்."),
}
HOW = (" Reply YES or NO.", " YES ya NO likhiye.", " हाँ या नहीं लिखें।", " ஆம் அல்லது இல்லை என்று பதிலளியுங்கள்.")
for name in [n for n in T if n.startswith("confirm_")]:
    T[name] = tuple(question + how for question, how in zip(T[name], HOW))

LANGS = ("en", "hinglish", "hi", "ta")


def say(key, lang, **values):
    return T[key][LANGS.index(lang)].format(**values)


def detect(text, current):
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words & {"hai", "haan", "nahi", "kal", "parso", "bhej", "karo", "kya", "mein", "tha", "chahiye", "lunga", "batao", "tum"}:
        return "hinglish"
    if text.strip().lower() == "stop" or not words:
        return current
    return "en"
