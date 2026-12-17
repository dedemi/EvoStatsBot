import discord
import random

from config import COOLDOWN_EXEMPT_USER_IDS, command_mention

DOCKER_ADJECTIVES = (
    "admiring", "adoring", "affectionate", "agitated", "amazing", "angry", "awesome",
    "beautiful", "blissful", "bold", "boring", "brave", "busy", "careful", "clever",
    "compassionate", "competent", "condescending", "confident", "cool", "cranky",
    "crazy", "dazzling", "determined", "distracted", "dreamy", "eager", "ecstatic",
    "elastic", "elated", "elegant", "eloquent", "epic", "exciting", "fervent",
    "festive", "flamboyant", "focused", "friendly", "frosty", "funny", "gallant",
    "gifted", "goofy", "gracious", "great", "happy", "hardcore", "heuristic",
    "hopeful", "hungry", "infallible", "inspiring", "interesting", "intelligent",
    "jolly", "jovial", "keen", "kind", "laughing", "loving", "lucid", "magical",
    "mystifying", "modest", "musing", "naughty", "nervous", "nice", "nifty",
    "nostalgic", "objective", "optimistic", "peaceful", "pedantic", "pensive",
    "practical", "priceless", "quirky", "quizzical", "relaxing", "reverent",
    "romantic", "sad", "serene", "sharp", "silly", "sleepy", "stoic", "strange",
    "stupefied", "suspicious", "sweet", "tender", "thirsty", "trusting", "unruffled",
    "upbeat", "vibrant", "vigilant", "vigorous", "wizardly", "wonderful",
    "xenodochial", "youthful", "zealous", "zen"
)

DOCKER_SURNAMES = (
    "albattani", "allen", "almeida", "antonelli", "agnesi", "archimedes", "ardinghelli",
    "aryabhata", "austin", "babbage", "banach", "banzai", "bardeen", "bartik", "bassi",
    "beaver", "bell", "benz", "bhabha", "bhaskara", "black", "blackburn", "blackwell",
    "bohr", "booth", "borg", "bose", "bouman", "bradley", "brahmagupta", "brattain",
    "brown", "buck", "burnell", "canonero", "carson", "cartwright", "carver", "cerf",
    "chandrasekhar", "chaplygin", "chatelet", "chatterjee", "chebyshev", "cochran",
    "colden", "cori", "cray", "curie", "darwin", "davinci", "dawid", "deane",
    "dijkstra", "dirac", "dixon", "donaldson", "elion", "ellis", "engelbart", "euclid",
    "euler", "ferdinand", "fermi", "feynman", "franklin", "galagali", "galileo",
    "galois", "ganguly", "gates", "gauss", "germain", "goldberg", "goldstine",
    "goldwasser", "golick", "goodall", "greider", "grothendieck", "haas", "hamilton",
    "haslett", "hassan", "hawking", "hellman", "hermann", "herschel", "hertz",
    "heyrovsky", "hodgkin", "hofstadter", "hoover", "hopper", "hugle", "irian",
    "iskandar", "jackson", "jang", "jennings", "jepsen", "johnson", "joliot", "jones",
    "kalam", "kapitsa", "kare", "keldysh", "keller", "kepler", "khayyam", "khorana",
    "kilby", "kirch", "knuth", "kowalevski", "lalande", "lamarr", "lamport", "leakey",
    "leavitt", "lebedev", "lemaitre", "letamendi", "lidz", "linnaeus", "lions",
    "liskov", "lovelace", "lumiere", "mahavira", "margulis", "matsumoto", "maxwell",
    "mayer", "mccarthy", "mcclintock", "mclaren", "mclean", "mcnulty", "mendel",
    "mendeleev", "meitner", "meninsky", "merkle", "mestorf", "mirzakhani", "moore",
    "morse", "moulin", "bowman", "mueller", "muntz", "murasaki", "napier", "nash",
    "vonneumann", "newton", "nightingale", "nobel", "noether", "northcutt", "noyce",
    "panini", "pare", "pascal", "pasteur", "payne", "penrose", "poincare", "poitras",
    "proskuriakova", "ptolemy", "raman", "ramanujan", "ride", "montalcini", "ritchie",
    "rhodes", "robinson", "roentgen", "rosalind", "rubin", "saha", "sammet",
    "sanderson", "satoshi", "shamir", "shannon", "shaw", "shirley", "shockley",
    "shtern", "sinoussi", "snyder", "somerville", "spalding", "spence", "stallman",
    "stonebraker", "sutherland", "swanson", "swartz", "swirles", "taussig",
    "tereshkova", "tesla", "tharp", "thompson", "torvalds", "tu", "turing",
    "varahamihira", "vaughan", "visvesvaraya", "volhard", "villani", "wescoff",
    "wilbur", "wiles", "williams", "williamson", "wilson", "wing", "wozniak",
    "wright", "wu", "yalman", "yamazaki", "yonsing", "zhukovsky"
)

def generate_docker_name() -> str:
    while True:
        adj = random.choice(DOCKER_ADJECTIVES)
        name = random.choice(DOCKER_SURNAMES)
        full_name = f"{adj}_{name}"
        
        if full_name == "boring_wozniak":
            continue
            
        return full_name

def exp_calc(level: int) -> int:
    if not level or level <= 0:
        return 0
    return 1000 + 100 * ((level ** 5) - 1) + 30000 * (level - 1)

def get_total_points(lvl: int, points_on_lvl: int) -> int:
    return exp_calc(lvl) + points_on_lvl

def parse_duration(seconds: float) -> str:
    seconds = int(seconds)
    
    if seconds < 60:
        return "less than a minute"
        
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    
    duration_parts = []
    if days > 0:
        duration_parts.append(f'{days} days')
    if hours > 0:
        duration_parts.append(f'{hours} hours')
    if minutes > 0:
        duration_parts.append(f'{minutes} minutes')
        
    return ', '.join(duration_parts)

def add_delimiter(number: int) -> str:
    return f"{number:,}"

def lvl_color(level: int) -> int:
    color_map = [
        (range(1, 4), 0x00C9FF),
        (range(4, 7), 0x00AB08),
        (range(7, 10), 0xF4F000),
        (range(10, 13), 0xFFB900),
        (range(13, 16), 0xFF1B00),
        (range(16, 20), 0x813DFF),
        (range(20, 25), 0xEE00FD),
        (range(25, 30), 0xFFFFFF),
        (range(30, 35), 0x00FF8B),
        (range(35, 40), 0xBDBDBD),
        (range(40, 45), 0xFF8700),
        (range(45, 50), 0x009CDF),
        (range(50, 55), 0x0AE793)
    ]
    
    if level <= 0:
        return 0xB2B2B2
        
    for lvl_range, color in color_map:
        if level in lvl_range:
            return color
            
    return 0x0AE793 

def verification_required_message() -> str:
    return f"You need to link your EvoWorld account first! Use {command_mention('verify')} to get started."


def custom_cooldown(rate, per):
    def predicate(interaction: discord.Interaction):
        if interaction.user.id in COOLDOWN_EXEMPT_USER_IDS:
            return None
        return discord.app_commands.Cooldown(rate, per)

    return discord.app_commands.checks.dynamic_cooldown(predicate, key=lambda i: i.user.id)
