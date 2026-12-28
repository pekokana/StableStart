# 国は6つ。世界地図の地域（6つ）と1対1で対応する。
# 1国あたり馬主6人・調教師4人・馬18頭（初期108頭）。
# 初期頭数が少ないと創設世代の引退で現役数が急減するため、
# 自然な繁殖で回る規模にしている。
COUNTRY_TEMPLATES = [
    {"name": "A", "speed_bias": 0.1, "stamina_bias": -0.05},
    {"name": "B", "speed_bias": -0.05, "stamina_bias": 0.1},
    {"name": "C", "speed_bias": 0.0, "stamina_bias": 0.0},
    {"name": "D", "speed_bias": 0.06, "stamina_bias": 0.06},
    {"name": "E", "speed_bias": -0.08, "stamina_bias": 0.04},
    {"name": "F", "speed_bias": 0.04, "stamina_bias": -0.08},
]

OWNER_COUNT = 6
TRAINER_COUNT = 4
HORSE_COUNT = 18
