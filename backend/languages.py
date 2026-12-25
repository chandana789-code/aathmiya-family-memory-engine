"""10-Indian-Language Registry for AATHMIYA (Powered by Sarvam AI).

Supports 10 scheduled Indian languages across:
  - Saaras v4 STT (`language_code`)
  - Sarvam Translate v1 (`target_language_code`, 22 scheduled languages)
  - Mayura v1 (conversational translation for supported locales)
  - Bulbul v4 Flash / v3 TTS (`language_code` / `target_language_code`)
  - Regional kinship terms preserved alongside English glosses
"""
from __future__ import annotations

from typing import Dict, List

SUPPORTED_LANGUAGES: List[Dict] = [
    {
        "code": "te-IN",
        "name": "Telugu",
        "native_name": "తెలుగు",
        "short": "TE",
        "sample_title": "కుటుంబం విజయవాడకు మారిన సంఘటన",
        "kinship_examples": ["అమ్మమ్మ (Ammamma)", "పెద్ద మామయ్య (Pedda Mamayya)", "బాబాయి (Babai)"],
        "greeting": "నమస్కారం",
        "sample_question": "అమ్మా, మీరు విజయవాడలో కొత్త బడిలో చేరినప్పుడు 1986 గోదావరి వరదలు అప్పటికే జరిగాయా? లేక మనం అక్కడికి వెళ్లిన తర్వాతే ఆ వరదలు వచ్చాయా?",
        "placeholder": "ఉదా: మేము 1986 గోదావరి వరదలు తర్వాత బెజవాడకు వచ్చాం. రైల్వే ఉద్యోగం బదిలీ అయింది.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "hi-IN",
        "name": "Hindi",
        "native_name": "हिन्दी",
        "short": "HI",
        "sample_title": "परिवार का विजयवाड़ा स्थानांतरण",
        "kinship_examples": ["नानी (Nani)", "बड़े मामाजी (Bade Mamaji)", "चाचाजी (Chachaji)"],
        "greeting": "नमस्ते",
        "sample_question": "माँ, जब आपने विजयवाड़ा के नए स्कूल में दाखिला लिया, तब क्या 1986 की गोदावरी बाढ़ पहले ही आ चुकी थी, या हमारे वहाँ जाने के बाद आई थी?",
        "placeholder": "उदा: हम 1986 की गोदावरी बाढ़ के बाद विजयवाड़ा आए थे। पिताजी का रेलवे में तबादला हुआ था।",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "ta-IN",
        "name": "Tamil",
        "native_name": "தமிழ்",
        "short": "TA",
        "sample_title": "குடும்பம் விஜயவாடாவிற்கு இடம்பெயர்ந்த நிகழ்வு",
        "kinship_examples": ["பாட்டி (Paatti)", "பெரிய மாமா (Periya Mama)", "சித்தப்பா (Chithappa)"],
        "greeting": "வணக்கம்",
        "sample_question": "அம்மா, நீங்கள் விஜயவாடா புதிய பள்ளியில் சேர்ந்தபோது 1986 கோதாவரி வெள்ளம் ஏற்கனவே வந்திருந்ததா, அல்லது நாம் சென்ற பிறகு வந்ததா?",
        "placeholder": "எ.கா: 1986 கோதாவரி வெள்ளத்திற்குப் பிறகு நாங்கள் விஜயவாடாவிற்கு வந்தோம்.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "kn-IN",
        "name": "Kannada",
        "native_name": "ಕನ್ನಡ",
        "short": "KN",
        "sample_title": "ಕುಟುಂಬದ ವಿಜಯವಾಡ ಸ್ಥಳಾಂತರ ಘಟನೆ",
        "kinship_examples": ["ಅಜ್ಜಿ (Ajji)", "ದೊಡ್ಡ ಮಾವ (Dodda Maava)", "ಚಿಕ್ಕಪ್ಪ (Chikkappa)"],
        "greeting": "ನಮಸ್ಕಾರ",
        "sample_question": "ಅಮ್ಮ, ನೀವು ವಿಜಯವಾಡದ ಹೊಸ ಶಾಲೆಗೆ ಸೇರಿದಾಗ 1986ರ ಗೋದಾವರಿ ಪ್ರವಾಹ ಆಗಲೇ ಬಂದಿತ್ತೇ, ಅಥವಾ ನಾವು ಅಲ್ಲಿಗೆ ಹೋದ ಮೇಲೆ ಬಂದಿತೇ?",
        "placeholder": "ಉದಾ: 1986ರ ಗೋದಾವರಿ ಪ್ರವಾಹದ ನಂತರ ನಾವು ವಿಜಯವಾಡಕ್ಕೆ ಬಂದೆವು.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "ml-IN",
        "name": "Malayalam",
        "native_name": "മലയാളം",
        "short": "ML",
        "sample_title": "കുടുംബം വിജയവാഡയിലേക്ക് മാറിയ സംഭവം",
        "kinship_examples": ["അമ്മൂമ്മ (Ammoomma)", "വലിയ അമ്മാവൻ (Valiya Ammaavan)", "ചിറ്റപ്പൻ (Chittappan)"],
        "greeting": "നമസ്കാരം",
        "sample_question": "അമ്മേ, വിജയവാഡയിലെ പുതിയ സ്കൂളിൽ ചേർന്നപ്പോൾ 1986-ലെ ഗോദാവരി പ്രളയം കഴിഞ്ഞിരുന്നോ, അതോ നമ്മൾ അവിടെ എത്തിയ ശേഷമാണോ ഉണ്ടായത്?",
        "placeholder": "ഉദാ: 1986-ലെ ഗോദാവരി പ്രളയത്തിന് ശേഷമാണ് ഞങ്ങൾ വിജയവാഡയിലേക്ക് മാറിയത്.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "mr-IN",
        "name": "Marathi",
        "native_name": "मराठी",
        "short": "MR",
        "sample_title": "कुटुंबाचे विजयवाडा येथे स्थलांतर",
        "kinship_examples": ["आजी (Aaji)", "मोठे मामा (Mothe Mama)", "काका (Kaka)"],
        "greeting": "नमस्कार",
        "sample_question": "आई, तू विजयवाड्यातील नवीन शाळेत प्रवेश घेतला तेव्हा 1986 चा गोदावरी महापूर आधीच येऊन गेला होता का, की आपण गेल्यानंतर आला?",
        "placeholder": "उदा: 1986 च्या गोदावरी पुरानंतर आम्ही विजयवाड्याला आलो.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "bn-IN",
        "name": "Bengali",
        "native_name": "বাংলা",
        "short": "BN",
        "sample_title": "পরিবারের বিজয়ওয়াড়া স্থানান্তরের ঘটনা",
        "kinship_examples": ["দিদিমা (Didima)", "বড় মামা (Boro Mama)", "কাকা (Kaka)"],
        "greeting": "নমস্কার",
        "sample_question": "মা, তুমি যখন বিজয়ওয়াড়ার নতুন স্কুলে ভর্তি হলে, তখন কি ১৯৮৬-এর গোদাবরী বন্যা হয়ে গিয়েছিল, নাকি আমরা যাওয়ার পরে হয়েছিল?",
        "placeholder": "উদা: ১৯৮৬ সালের গোদাবরী বন্যার পর আমরা বিজয়ওয়াড়ায় চলে আসি।",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "gu-IN",
        "name": "Gujarati",
        "native_name": "ગુજરાતી",
        "short": "GU",
        "sample_title": "પરિવારનું વિજયવાડા સ્થળાંતર",
        "kinship_examples": ["નાની (Nani)", "મોટા મામા (Mota Mama)", "કાકા (Kaka)"],
        "greeting": "નમસ્તે",
        "sample_question": "મમ્મી, જ્યારે તમે વિજયવાડાની નવી શાળામાં જોડાયા ત્યારે 1986નું ગોદાવરી પૂર આવી ચૂક્યું હતું, કે આપણે ગયા પછી આવ્યું?",
        "placeholder": "દા.ત.: 1986ના ગોદાવરી પૂર પછી અમે વિજયવાડા આવ્યા હતા.",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "pa-IN",
        "name": "Punjabi",
        "native_name": "ਪੰਜਾਬੀ",
        "short": "PA",
        "sample_title": "ਪਰਿਵਾਰ ਦਾ ਵਿਜੇਵਾੜਾ ਤਬਾਦਲਾ",
        "kinship_examples": ["ਨਾਨੀ (Nani)", "ਵੱਡੇ ਮਾਮਾ ਜੀ (Vadde Mamaji)", "ਚਾਚਾ ਜੀ (Chachaji)"],
        "greeting": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ",
        "sample_question": "ਮਾਂ, ਜਦੋਂ ਤੁਸੀਂ ਵਿਜੇਵਾੜਾ ਦੇ ਨਵੇਂ ਸਕੂਲ ਵਿੱਚ ਦਾਖਲ ਹੋਏ ਸੀ, ਕੀ 1986 ਦਾ ਗੋਦਾਵਰੀ ਹੜ੍ਹ ਪਹਿਲਾਂ ਆ ਚੁੱਕਾ ਸੀ ਜਾਂ ਸਾਡੇ ਜਾਣ ਤੋਂ ਬਾਅਦ ਆਇਆ?",
        "placeholder": "ਉਦਾ: ਅਸੀਂ 1986 ਦੇ ਗੋਦਾਵਰੀ ਹੜ੍ਹ ਤੋਂ ਬਾਅਦ ਵਿਜੇਵਾੜਾ ਆਏ ਸੀ।",
        "tts_fallback_speaker": "priya",
    },
    {
        "code": "od-IN",
        "name": "Odia",
        "native_name": "ଓଡ଼ିଆ",
        "short": "OD",
        "sample_title": "ପରିବାରର ବିଜୟୱାଡ଼ା ସ୍ଥାନାନ୍ତର ଘଟଣା",
        "kinship_examples": ["ଆଈ (Aai)", "ବଡ଼ ମାମୁଁ (Bada Mamu)", "ଦାଦା (Dada)"],
        "greeting": "ନମସ୍କାର",
        "sample_question": "ମାଆ, ତୁମେ ବିଜୟୱାଡ଼ାର ନୂଆ ବିଦ୍ୟାଳୟରେ ଯୋଗଦେବା ବେଳେ ୧୯୮୬ ଗୋଦାବରୀ ବନ୍ୟା ହୋଇସାରିଥିଲା କି, ନା ଆମେ ଯିବା ପରେ ଆସିଲା?",
        "placeholder": "ଉଦା: ୧୯୮୬ ଗୋଦାବରୀ ବନ୍ୟା ପରେ ଆମେ ବିଜୟୱାଡ଼ାକୁ ଆସିଥିଲୁ।",
        "tts_fallback_speaker": "priya",
    },
]

LANGUAGE_BY_CODE: Dict[str, Dict] = {l["code"]: l for l in SUPPORTED_LANGUAGES}


def get_language(code: str) -> Dict:
    return LANGUAGE_BY_CODE.get(code, SUPPORTED_LANGUAGES[0])
