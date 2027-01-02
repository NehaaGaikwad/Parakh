"""Build data/foods/alternatives.json: foods and simple meals that can stand in for packaged ones.

Every number comes from USDA FoodData Central, SR Legacy (public domain). A dish is the
sum of its listed ingredients, including the oil, salt and sugar it lists. Foods with no
suitable record carry no numbers. Each food is described by how it is eaten (taste,
texture, temperature, fullness, occasions, preparation time); matching uses those
descriptions, never a product name.

    python -I scripts/build_food_library.py <FoodData_Central_sr_legacy_food_json.zip>
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "foods" / "alternatives.json"
NUMBERS = {"208": "energy", "203": "protein", "204": "fat", "606": "saturated_fat", "605": "trans_fat",
           "205": "carbohydrates", "291": "fiber", "269": "sugars", "307": "sodium"}

# Ingredient name -> FoodData Central id.
I = {
    "oats": 173904, "bulgur": 170688, "semolina": 168933, "rice": 169756, "brown rice, cooked": 169704, "urad dal": 174259,
    "toor dal": 172436, "moong": 174256, "moong, boiled": 174257, "chickpeas, boiled": 173757, "besan": 174288, "lentils, boiled": 172421,
    "rajma, boiled": 175194, "lobia, boiled": 173759, "wheat flour": 168893, "brown bread": 172688, "quinoa, cooked": 168917,
    "sprouted moong": 169957, "corn, boiled": 169999, "edamame": 168411,
    "onion": 170000, "tomato": 170457, "carrot": 170393, "peas": 170419, "cucumber": 168409, "capsicum": 170427, "spinach": 168462,
    "beetroot": 169145, "cabbage": 169975, "radish": 169276, "mushroom": 169251, "cauliflower": 169986, "potato, boiled": 170440,
    "sweet potato, boiled": 168484, "sweet potato": 168482, "lemon juice": 167747, "ginger": 169231, "mint": 173475,
    "oil": 171025, "salt": 173468, "sugar": 169655, "cocoa": 169593, "cinnamon": 171320,
    "apple": 171688, "banana": 173944, "guava": 173044, "orange": 169097, "papaya": 169926, "watermelon": 167765, "pomegranate": 169134,
    "mango": 169910, "sapota": 167759, "jamun": 168150, "pineapple": 169124, "muskmelon": 169092, "pear": 169118, "grapes": 174683,
    "strawberries": 167762, "kiwi": 168153, "avocado": 171705,
    "dates": 171726, "raisins": 168165, "figs": 174665, "almonds": 170567, "walnuts": 170187, "pistachios": 170184, "cashews": 170162,
    "peanuts": 173806, "pumpkin seeds": 170556, "sunflower seeds": 170562, "flaxseed": 169414, "chia": 170554, "sesame": 170150,
    "coconut": 170169, "peanut butter": 172470,
    "curd": 170886, "strained curd": 170894, "milk": 170872, "soya milk": 175215, "tofu": 172475, "egg": 173424, "egg white": 172183,
    "chicken": 171477, "popcorn": 170246, "water": 174158, "tea": 173227, "green tea": 171917, "coffee": 171890, "coconut water": 170174,
    "hummus": 172454,
}
MILK_PARTS = {"curd", "strained curd", "milk"}
ALLERGEN_OF = {"oats": "gluten", "bulgur": "gluten", "semolina": "gluten", "wheat flour": "gluten", "brown bread": "gluten",
               "curd": "milk", "strained curd": "milk", "milk": "milk", "tofu": "soybeans", "soya milk": "soybeans", "edamame": "soybeans",
               "egg": "egg", "egg white": "egg", "peanuts": "peanuts", "peanut butter": "peanuts", "almonds": "nuts", "walnuts": "nuts",
               "pistachios": "nuts", "cashews": "nuts", "sesame": "sesame", "hummus": "sesame"}

FOODS: list[dict] = []


def food(key: str, name: str, group: str, traits: str, minutes: int | None, parts: str | None, method: str,
         article: str, also: str = "", allergens: str = "") -> None:
    """``parts`` is "ingredient grams, ...". ``traits`` is words read by the matcher."""
    FOODS.append({"id": key, "name": name, "group": group, "traits": traits.split(), "prep_minutes": minutes,
                  "parts": [(name, float(grams)) for name, grams in re.findall(r"([a-z][a-z ,]*?) ([\d.]+)(?:, |$)", parts)] if parts else None,
                  "method": method, "article": article, "also": [a.strip() for a in also.split(",") if a.strip()],
                  "extra_allergens": allergens.split()})


VEG = "onion 30, tomato 40, carrot 30, peas 30"
CHOP = "onion 25, tomato 40, cucumber 40, lemon juice 5"

# --- Warm meals ---------------------------------------------------------------
MEAL = "meal savoury warm soft filling breakfast lunch dinner"
food("vegetable-oats", "Vegetable oats", "meal", MEAL + " masala snack", 15, f"oats 40, {VEG}, oil 5, salt 1", "Saute the vegetables, add oats and water, and simmer until thick.", "Rolled oats", "masala oats")
food("vegetable-dalia", "Vegetable dalia", "meal", MEAL, 25, f"bulgur 50, {VEG}, oil 5, salt 1", "Roast the cracked wheat, then cook it soft with the vegetables. Values use USDA bulgur, the closest record to dalia.", "Bulgur", "daliya, broken wheat")
food("vegetable-upma", "Vegetable upma", "meal", MEAL + " masala", 20, f"semolina 50, {VEG}, oil 7, salt 1", "Roast the semolina, then stir it into tempered vegetables and water.", "Upma", "rava upma, uppittu")
food("vegetable-poha", "Vegetable poha", "meal", MEAL + " tangy snack", 15, None, "Rinsed flattened rice tempered with onion, peas and a little oil.", "Poha (rice)", "pohe, aval")
food("idli-sambar", "Idli with sambar", "meal", MEAL + " tangy", 25, f"rice 30, urad dal 12, toor dal 20, tomato 40, onion 30, carrot 30, oil 3, salt 1.5", "Steamed idlis from fermented batter with vegetable sambar. Time assumes the batter is ready.", "Idli", "idly")
food("moong-khichdi", "Vegetable moong khichdi", "meal", MEAL, 30, f"rice 35, moong 30, {VEG}, oil 5, salt 1.5", "Pressure cook rice, moong and vegetables together.", "Khichdi", "khichri")
food("dal-roti", "Dal with two rotis", "meal", MEAL, 35, "wheat flour 60, lentils, boiled 150, tomato 40, onion 30, oil 5, salt 1.5", "Whole wheat rotis with tempered dal.", "Roti", "dal chapati")
food("dal-brown-rice", "Dal with brown rice", "meal", MEAL, 35, "lentils, boiled 150, brown rice, cooked 150, oil 5, salt 1", "Tempered dal over brown rice.", "Dal", "dal chawal")
food("rajma-rice", "Rajma with brown rice", "meal", MEAL + " masala", 40, "rajma, boiled 150, brown rice, cooked 120, onion 30, tomato 60, oil 5, salt 1.5", "Kidney beans in an onion-tomato gravy. Time assumes the beans are soaked.", "Rajma", "rajma chawal")
food("besan-chilla", "Besan chilla", "meal", MEAL + " crisp masala snack", 15, "besan 50, onion 30, tomato 30, capsicum 20, oil 5, salt 1", "Thin savoury pancake of gram flour batter and vegetables.", "Chilla (food)", "besan cheela, puda")
food("moong-chilla", "Moong dal chilla", "meal", MEAL + " crisp snack", 20, "moong 50, onion 30, spinach 30, oil 5, salt 1", "Pancake of ground soaked moong. Time assumes the moong is soaked.", "Pesarattu", "pesarattu")
food("vegetable-sandwich", "Vegetable sandwich on brown bread", "meal", "meal savoury soft filling breakfast snack ontogo", 10, "brown bread 60, cucumber 40, tomato 40, onion 15, curd 30, salt 0.5", "Brown bread with vegetables and a curd spread.", "Vegetable sandwich")
food("sundal", "Chickpea sundal", "meal", "meal savoury warm soft filling snack tea postworkout", 20, "chickpeas, boiled 120, coconut 10, oil 3, salt 0.8", "Boiled chickpeas tempered with mustard, curry leaves and coconut. Time assumes boiled chickpeas.", "Sundal")
food("quinoa-bowl", "Vegetable quinoa bowl", "meal", "meal savoury warm soft filling lunch dinner", 25, "quinoa, cooked 150, capsicum 40, carrot 30, peas 30, oil 5, salt 1", "Cooked quinoa tossed with vegetables.", "Quinoa")
food("oats-porridge", "Oats porridge with banana", "meal", "meal sweet warm creamy soft filling breakfast dessert banana", 10, "oats 40, milk 150, banana 60", "Oats simmered in milk, topped with banana.", "Porridge", "oatmeal")
food("egg-vegetables", "Boiled eggs with vegetables", "protein", "meal savoury soft filling protein breakfast snack postworkout", 12, "egg 100, cucumber 60, tomato 60, salt 0.5", "Two boiled eggs with sliced vegetables.", "Boiled egg")
food("chicken-salad", "Grilled chicken salad", "protein", "meal savoury filling protein salad lunch dinner postworkout", 20, "chicken 100, cucumber 60, tomato 60, onion 20, lemon juice 10, oil 4, salt 1", "Cooked chicken breast with raw vegetables and lemon.", "Chicken salad")
food("clear-soup", "Homemade vegetable soup", "meal", "meal savoury warm liquid light lunch dinner", 20, "carrot 40, cabbage 40, tomato 60, mushroom 30, onion 20, salt 1.5", "Chopped vegetables simmered in water.", "Vegetable soup")

# --- Crunchy and savoury --------------------------------------------------------
SNACK = "savoury crunchy snack tea light"
food("roasted-chana", "Roasted chana", "legume_snack", SNACK + " filling ontogo", 0, None, "Dry roasted Bengal gram, without added salt.", "Chana dal", "bhuna chana, phutana")
food("roasted-makhana", "Roasted makhana", "legume_snack", SNACK + " ontogo masala", 10, None, "Fox nuts roasted with a little ghee or oil.", "Euryale ferox", "phool makhana, fox nuts")
food("roasted-chickpeas", "Oven-roasted chickpeas", "legume_snack", SNACK + " filling masala", 40, "chickpeas, boiled 100, oil 5, salt 0.8", "Dry boiled chickpeas, toss with oil and spices, and roast until crisp.", "Chickpea")
food("plain-popcorn", "Plain air-popped popcorn", "grain_snack", SNACK + " dessert", 5, "popcorn 30", "Popped without oil or salt.", "Popcorn")
food("masala-popcorn", "Lightly spiced popcorn", "grain_snack", SNACK + " masala", 8, "popcorn 30, oil 4, salt 0.6", "Air-popped corn tossed with a little oil, salt and chilli.", "Popcorn maker")
food("sweet-potato-chips", "Baked sweet potato chips", "grain_snack", SNACK + " chips ", 35, "sweet potato 150, oil 5, salt 0.8", "Slice thin, brush with oil and bake until crisp.", "Sweet potato fries")
food("crunchy-vegetables", "Carrot and cucumber sticks with hung curd", "vegetable", SNACK + " cold fresh salad", 8, "carrot 60, cucumber 90, strained curd 50, salt 0.5", "Raw vegetable sticks with a spiced curd dip.", "Crudités", "gajar kheera")
food("chana-chaat", "Boiled chana chaat", "salad", "savoury tangy soft snack tea filling salad masala fresh", 10, f"chickpeas, boiled 100, {CHOP}, salt 0.6", "Boiled chickpeas with onion, tomato and cucumber. Time assumes boiled chickpeas.", "Chaat", "chole chaat")
food("sprouts-chaat", "Sprouted moong chaat", "salad", "savoury tangy crunchy snack light salad fresh breakfast masala", 10, f"sprouted moong 100, {CHOP}, salt 0.5", "Sprouted moong with vegetables and lemon. Lightly steam if preferred.", "Sprouting", "moong sprouts")
food("corn-chaat", "Sweet corn chaat", "salad", "savoury tangy soft snack tea warm masala corn", 10, f"corn, boiled 120, {CHOP}, salt 0.6", "Boiled corn with lemon and spices.", "Sweet corn", "bhutta")
food("roasted-peanuts", "Dry roasted peanuts, unsalted", "nuts", "savoury neutral crunchy snack tea ontogo nut filling", 0, "peanuts 30", "Dry roasted, no salt.", "Peanut", "moongfali")
food("pumpkin-seeds", "Pumpkin and sunflower seeds", "nuts", "savoury neutral crunchy snack ontogo light postworkout", 0, "pumpkin seeds 15, sunflower seeds 10", "A small handful, unsalted.", "Pumpkin seed")
food("edamame", "Steamed edamame", "legume_snack", "savoury soft snack protein warm", 8, "edamame 100", "Young soybeans, steamed.", "Edamame")
food("murmura-bhel", "Vegetable bhel with sprouts", "salad", "savoury tangy crunchy snack tea masala", 10, None, "Puffed rice tossed with sprouts, onion and tomato, without fried sev.", "Bhelpuri", "bhel")

# --- Salads and bowls ------------------------------------------------------------
SALAD = "salad savoury cold fresh crunchy light lunch dinner"
food("kachumber", "Cucumber tomato salad", "salad", SALAD + " tangy snack", 7, f"cucumber 100, tomato 60, onion 25, lemon juice 10, salt 0.5", "Chopped, dressed with lemon.", "Kachumbari", "kachumber")
food("carrot-salad", "Carrot and peanut salad", "salad", SALAD + " snack nut", 10, "carrot 100, peanuts 10, lemon juice 10, salt 0.5", "Grated carrot with crushed peanuts.", "Carrot salad", "koshimbir")
food("beet-salad", "Beetroot and curd salad", "salad", SALAD + " creamy", 10, "beetroot 80, curd 80, salt 0.5", "Grated beetroot folded into curd.", "Beetroot salad", "pachadi")
food("rajma-salad", "Kidney bean salad", "salad", "salad savoury tangy soft filling lunch snack fresh protein", 10, f"rajma, boiled 100, {CHOP}, capsicum 30, salt 0.6", "Boiled rajma with raw vegetables.", "Bean salad")

# --- Fruit ------------------------------------------------------------------------
FRUIT = "fruit sweet fresh light snack dessert"


def fruit(key: str, name: str, part: str, grams: float, traits: str, article: str, also: str, serving: str) -> None:
    food(key, name, "fruit", f"{FRUIT} {traits}", 3, f"{part} {grams}", serving, article, also)


fruit("apple", "Apple", "apple", 180, "crunchy apple ontogo tea", "Honeycrisp", "seb", "One medium apple, with skin.")
fruit("banana", "Banana", "banana", 120, "soft creamy banana ontogo filling postworkout breakfast", "Banana", "kela", "One medium banana.")
fruit("guava", "Guava", "guava", 110, "crunchy tangy ontogo tea", "Guava", "amrud, peru", "One medium guava.")
fruit("orange", "Orange", "orange", 130, "juicy tangy orange ontogo", "Orange (fruit)", "santra", "One whole orange, not juiced.")
fruit("papaya", "Papaya", "papaya", 150, "soft breakfast", "Papaya", "papita", "A bowl of cubes.")
fruit("watermelon", "Chilled watermelon", "watermelon", 200, "juicy cold", "Watermelon", "tarbooj", "A bowl of chilled cubes.")
fruit("pomegranate", "Pomegranate", "pomegranate", 120, "juicy crunchy tangy", "Pomegranate", "anar", "A small bowl of arils.")
fruit("mango", "Fresh mango", "mango", 150, "soft juicy mango", "Mango", "aam", "A bowl of cubes, in season.")
fruit("sapota", "Chikoo", "sapota", 120, "soft", "Manilkara zapota", "sapota", "Two small fruit.")
fruit("jamun", "Jamun", "jamun", 100, "juicy tangy", "Syzygium cumini", "java plum", "A bowl, in season.")
fruit("pineapple", "Pineapple", "pineapple", 150, "juicy tangy pineapple", "Pineapple", "ananas", "A bowl of cubes.")
fruit("muskmelon", "Muskmelon", "muskmelon", 180, "juicy cold", "Cantaloupe", "kharbooja", "A bowl of cubes.")
fruit("pear", "Pear", "pear", 170, "juicy crunchy ontogo", "Pear", "nashpati", "One medium pear.")
fruit("grapes", "Grapes", "grapes", 120, "juicy ontogo grape", "Grape", "angoor", "A small bunch.")
fruit("strawberries", "Strawberries", "strawberries", 150, "juicy tangy strawberry berry", "Strawberry", "", "A bowl.")
fruit("kiwi", "Kiwi", "kiwi", 150, "juicy tangy", "Kiwifruit", "", "Two kiwis.")
food("fruit-bowl", "Mixed fruit bowl", "fruit", FRUIT + " juicy crunchy cold breakfast mango", 10, "papaya 60, pomegranate 40, apple 60, orange 60", "Chopped seasonal fruit.", "Fruit salad")

# --- Nuts and dried fruit ---------------------------------------------------------
NUT = "neutral sweet crunchy nut snack tea ontogo"
food("almonds", "Almonds", "nuts", NUT + " savoury almond postworkout", 0, "almonds 20", "A small handful, plain.", "Almond", "badam")
food("walnuts", "Walnuts", "nuts", NUT + " savoury", 0, "walnuts 15", "A few halves.", "Walnut", "akhrot")
food("pistachios", "Pistachios", "nuts", NUT + " savoury", 0, "pistachios 20", "A small handful, unsalted.", "Pistachio", "pista")
food("cashews", "Cashews", "nuts", NUT + " savoury cashew creamy", 0, "cashews 20", "A few, unsalted.", "Cashew", "kaju")
food("dates-almonds", "Dates with almonds", "dried_fruit", "sweet chewy crunchy snack dessert tea ontogo nut almond chocolate caramel", 3, "dates 30, almonds 10", "Two small dates stuffed with almonds.", "Date palm", "khajur badam")
food("date-cocoa-bites", "Date, walnut and cocoa bites", "dessert", "sweet chewy dessert snack chocolate nut ontogo postworkout", 15, "dates 30, walnuts 10, cocoa 5", "Blend, roll into small balls and chill.", "Energy bite")
food("figs-walnuts", "Dried figs with walnuts", "dried_fruit", "sweet chewy crunchy snack tea ontogo nut", 0, "figs 30, walnuts 10", "Two figs with a few walnut halves.", "Ficus carica", "anjeer")
food("raisins-peanuts", "Raisins with roasted peanuts", "dried_fruit", "sweet savoury chewy crunchy snack ontogo nut", 0, "raisins 20, peanuts 20", "A small handful of each.", "Raisin", "kishmish")
food("til-jaggery-free", "Sesame date squares", "dessert", "sweet chewy crunchy dessert snack tea", 15, "sesame 12, dates 30", "Roasted sesame pressed with date paste.", "Gajak", "til chikki without sugar")

# --- Dairy, protein and desserts ---------------------------------------------------
food("plain-curd", "Plain low-fat curd", "dairy", "neutral savoury creamy cold soft light curd breakfast snack dessert", 0, "curd 150", "Unsweetened.", "Dahi (curd)", "dahi")
food("roti-sabzi", "Two rotis with mixed vegetable sabzi", "meal", MEAL, 35, f"wheat flour 60, cauliflower 60, peas 30, carrot 30, onion 30, tomato 40, oil 7, salt 1.5", "Whole wheat rotis with a dry vegetable curry.", "Sabzi", "chapati sabzi")
food("chana-roti", "Chana curry with two rotis", "meal", MEAL + " masala", 40, "wheat flour 60, chickpeas, boiled 120, onion 30, tomato 60, oil 5, salt 1.5", "Chickpeas in onion-tomato gravy. Time assumes boiled chickpeas.", "Chana masala", "chole roti")
food("dosa-sambar", "Dosa with sambar", "meal", MEAL + " crisp tangy", 25, "rice 40, urad dal 15, toor dal 20, tomato 40, onion 30, carrot 30, oil 5, salt 1.5", "Thin dosa from fermented batter with vegetable sambar. Time assumes the batter is ready.", "Dosa", "dosai")
food("curd-rice", "Vegetable curd rice", "meal", MEAL + " creamy", 25, "rice 45, curd 120, cucumber 40, carrot 20, oil 3, salt 1", "Soft rice mixed with curd and vegetables, lightly tempered.", "Curd rice", "thayir sadam, dahi chawal")
food("veg-pulao", "Vegetable pulao with curd", "meal", MEAL + " masala", 30, f"rice 50, {VEG}, curd 60, oil 7, salt 1.5", "Rice cooked with vegetables and whole spices.", "Pilaf", "veg pulav")
food("egg-curry-roti", "Egg curry with two rotis", "meal", MEAL + " masala protein", 30, "wheat flour 60, egg 100, onion 30, tomato 60, oil 7, salt 1.5", "Boiled eggs in onion-tomato gravy with rotis.", "Egg curry", "anda curry")
food("chicken-curry-rice", "Chicken curry with brown rice", "meal", MEAL + " masala protein", 45, "chicken 100, brown rice, cooked 150, onion 40, tomato 60, oil 8, salt 1.5", "Lean chicken in a light gravy with brown rice.", "Chicken curry", "murgh curry")
food("hung-curd", "Fat-free strained curd", "dairy", "neutral savoury creamy cold protein curd dip dessert snack", 0, "strained curd 100", "Unsweetened.", "Strained yogurt", "hung curd, Greek yoghurt")
food("fruit-yogurt", "Curd with fruit and seeds", "dessert", "sweet creamy cold dessert breakfast snack fruit curd strawberry mango", 5, "curd 120, banana 40, pomegranate 30, flaxseed 5", "Curd topped with fruit and ground seeds.", "Parfait")
food("shrikhand-fruit", "Strained curd with mango", "dessert", "sweet creamy cold dessert curd mango", 5, "strained curd 100, mango 70", "Thick curd folded with fresh mango, no sugar.", "Shrikhand", "mango shrikhand without sugar")
food("banana-nice-cream", "Frozen banana ice", "dessert", "sweet creamy cold dessert banana frozen", 5, "banana 120, milk 30", "Blend frozen banana with a splash of milk. Time assumes the banana is frozen.", "Banana ice cream", "banana nice cream")
food("choco-banana-ice", "Frozen cocoa banana ice", "dessert", "sweet creamy cold dessert banana frozen chocolate", 5, "banana 120, cocoa 7, milk 30", "Frozen banana blended with unsweetened cocoa.", "Chocolate ice cream")
food("frozen-yogurt", "Frozen fruit curd", "dessert", "sweet creamy cold dessert frozen strawberry berry curd", 10, "strained curd 100, strawberries 80", "Freeze curd folded with fruit, then stir. Time excludes freezing.", "Frozen yogurt")
food("watermelon-popsicle", "Watermelon ice pops", "dessert", "sweet juicy cold dessert frozen light", 10, "watermelon 180, lemon juice 5", "Blend and freeze. Time excludes freezing.", "Ice pop", "fruit kulfi")
food("baked-apple", "Baked cinnamon apple", "dessert", "sweet soft warm dessert apple cinnamon", 25, "apple 180, cinnamon 2, walnuts 8", "Core, dust with cinnamon and bake with walnuts.", "Baked apple")
food("banana-peanut", "Banana with peanut butter", "dessert", "sweet creamy soft snack postworkout banana nut filling chocolate", 3, "banana 120, peanut butter 16", "Sliced banana with unsalted peanut butter.", "Peanut butter")
food("tofu", "Firm tofu", "protein", "neutral savoury soft protein lunch dinner", 10, "tofu 100", "Use where paneer would go.", "Tofu", "soya paneer")
food("tofu-bhurji", "Tofu vegetable bhurji", "protein", "savoury warm soft protein filling breakfast lunch dinner snack masala", 15, "tofu 100, onion 30, tomato 40, capsicum 20, oil 5, salt 1", "Crumbled tofu cooked with vegetables and spices.", "Tofu scramble")
food("moong-bowl", "Boiled moong bowl", "protein", "savoury warm soft protein filling lunch dinner postworkout", 25, "moong, boiled 150, tomato 40, onion 25, lemon juice 5, salt 0.6", "Whole green gram, boiled and seasoned.", "Mung bean", "sabut moong")

# --- Spreads and dips ---------------------------------------------------------------
food("hummus", "Homemade hummus", "spread", "dip savoury creamy", 10, "hummus 30", "Chickpeas blended with sesame, lemon and oil, as recorded by USDA.", "Hummus")
food("curd-mint-dip", "Mint curd dip", "spread", "dip savoury tangy creamy cold", 8, "strained curd 30, mint 5, salt 0.3", "Strained curd blended with mint.", "Raita", "pudina dahi")
food("peanut-chutney", "Fresh peanut chutney", "spread", "dip nutspread savoury nut", 10, "peanuts 15, lemon juice 5, salt 0.3", "Roasted peanuts ground with chilli and lemon.", "Peanut sauce")
food("tomato-chutney", "Fresh tomato chutney", "spread", "dip savoury tangy tomato", 12, "tomato 40, onion 10, oil 1, salt 0.3", "Cooked down without sugar.", "Tomato chutney")
food("mashed-fruit-spread", "Mashed fruit spread", "spread", "fruitspread sweet soft strawberry mango", 8, "strawberries 20, dates 5", "Mash berries with a little date and cook briefly. Keeps a few days chilled.", "Fruit preserves")

# --- Drinks -----------------------------------------------------------------------
DRINK = "drink liquid cold"
food("water", "Plain water", "drink", DRINK + " neutral light", 0, "water 250", "Nothing added.", "Drinking water", "paani")
food("lemon-water", "Unsweetened lemon water", "drink", DRINK + " tangy lemon light", 3, "water 240, lemon juice 15", "No sugar or salt.", "Lemonade", "nimbu pani")
food("mint-water", "Cucumber mint water", "drink", DRINK + " light lemon", 5, "water 230, cucumber 30, mint 5, lemon juice 5", "Steep in chilled water.", "Infused water")
food("iced-tea", "Unsweetened lemon iced tea", "drink", DRINK + " tea lemon light cola", 10, "tea 240, lemon juice 10", "Brew, chill and add lemon. No sugar.", "Iced tea")
food("green-tea", "Plain green tea", "drink", "drink liquid warm cold light tea", 5, "green tea 240", "Nothing added.", "Green tea")
food("black-coffee", "Black coffee", "drink", "drink liquid warm cold light coffee", 5, "coffee 240", "No sugar or milk. Contains caffeine.", "Coffee")
food("jeera-water", "Jeera water", "drink", "drink liquid warm cold light soda", 10, None, "Water steeped with roasted cumin.", "Jal-jeera", "jal jeera without sugar")
food("chaas", "Plain chaas", "drink", "drink liquid cold savoury tangy curd milkdrink", 5, "curd 60, water 190, salt 0.4", "Curd whisked into water with cumin.", "Chaas", "buttermilk, majjige, taak")
food("coconut-water", "Tender coconut water", "drink", DRINK + " sweet coconut", 0, "coconut water 240", "Fresh, nothing added.", "Coconut water", "nariyal pani, elaneer")
food("low-fat-milk", "Low-fat milk", "drink", "drink liquid creamy cold warm milkdrink milk breakfast", 0, "milk 200", "1% fat milk.", "Milk")
food("soy-milk", "Unsweetened soya milk", "drink", "drink liquid creamy cold milkdrink milk", 0, "soya milk 200", "Unsweetened, fortified.", "Soy milk", "soy drink")
food("banana-milk", "Banana smoothie without sugar", "drink", "drink liquid creamy cold sweet milkdrink banana breakfast postworkout filling", 5, "milk 150, banana 80", "Blend milk with banana.", "Smoothie")
food("cocoa-milk", "Unsweetened cocoa milk with date", "drink", "drink liquid creamy cold warm sweet milkdrink chocolate", 5, "milk 180, cocoa 5, dates 12", "Blend cocoa and one date into milk.", "Hot chocolate")
food("fruit-lassi", "Mango lassi without sugar", "drink", "drink liquid creamy cold sweet milkdrink mango curd", 5, "curd 100, mango 70, water 60", "Blend curd with fresh mango.", "Lassi")


def main() -> int:
    archive = zipfile.ZipFile(sys.argv[1])
    records = {item["fdcId"]: item for item in json.loads(archive.read(archive.namelist()[0]))["SRLegacyFoods"]}

    def per100(name: str) -> dict[str, float]:
        return {NUMBERS[row["nutrient"]["number"]]: float(row["amount"]) for row in records[I[name]]["foodNutrients"]
                if row.get("nutrient", {}).get("number") in NUMBERS and "amount" in row}

    entries = []
    for item in FOODS:
        parts = item.pop("parts")
        totals: dict[str, float] = {}
        ingredients, names = [], [name for name, _ in parts or []]
        if parts:
            rows = [(per100(name), grams) for name, grams in parts]
            # A nutrient missing from any ingredient is unknown for the whole dish, never zero.
            # Plain water and salt carry no record for some nutrients they cannot contain.
            for nutrient in NUMBERS.values():
                if all(nutrient in values or (name in ("salt", "water") and nutrient != "sodium") for (values, _), (name, _) in zip(rows, parts, strict=True)):
                    totals[nutrient] = round(sum(values.get(nutrient, 0.0) * grams / 100 for values, grams in rows), 2)
            ingredients = [{"name": name, "grams": grams, "fdc_id": I[name], "record": records[I[name]]["description"]} for name, grams in parts]
        allergens = sorted({ALLERGEN_OF[name] for name in names if name in ALLERGEN_OF} | set(item.pop("extra_allergens")))
        diet = "nonveg" if "chicken" in names else "egg" if "egg" in names else "vegetarian" if "milk" in allergens else "vegan"
        added = {"salt": sum(g for n, g in parts or [] if n == "salt"), "sugar": sum(g for n, g in parts or [] if n == "sugar"), "oil": sum(g for n, g in parts or [] if n == "oil")}
        entries.append({
            **item, "serving_g": round(sum(grams for _, grams in parts), 1) if parts else None, "per_serving": totals or None,
            "ingredients": ingredients or None, "allergens": allergens, "diet": diet, "added": added,
            "verification": "usda_reference" if parts else "no_composition_data",
        })
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "source": "USDA FoodData Central, SR Legacy (April 2018), public domain",
        "source_url": "https://fdc.nal.usda.gov/", "foods": entries,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(entries)} foods, {sum(1 for item in entries if item['per_serving'])} with numbers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
