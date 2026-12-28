"""Which of the four languages is she writing in? Script first, then common Roman-Hindi words."""
import re

HINGLISH_WORDS = set("""
hai hain hoon hun ho tha thi thay nahi nahin nhi nai kya kyun kyu kyunki mujhe mujhko mera meri mere hum humein
aap aapko aapka tum tumhe unhe unhone unka unki woh wo yeh ye ko ka ki ke se ne mein mai aur lekin magar toh
kaise kaisa kaun kaunsa kab kahan kar karna karun karti karte kehte kehti kaha bola bolun bolte baat karni
chahiye chahti chahta raha rahi rahe gaya gayi gaye jaana jana jaun liye wala wali wale bahut thoda abhi phir
bhi sirf agar ghar kaam naukri shaadi shadi beti beta log theek thik haan ji accha achha acha matlab yaar
padhai pehle baad saath bina sab kuch koi apna apni apne mana milta mili mila laga lagi dena dijiye diya
""".split())


def detect(text, default="en"):
    if re.search(r"[\u0600-\u06FF]", text):
        return "ur"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(w in HINGLISH_WORDS for w in words)
    if hits >= 2 or (hits and hits / len(words) >= 0.3):
        return "hinglish"
    # "ok", "yes", "Pune" say nothing about her language: keep the one she was using.
    return "en" if len(words) >= 4 else default
