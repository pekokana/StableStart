from sqlalchemy import (
    Column, Integer, String, Float, ForeignKey,
    Text, UniqueConstraint, Index
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

# ==============================
# 共通：時間管理
# ==============================
class TimeStampMixin:
    year = Column(Integer, index=True)
    month = Column(Integer)
    week = Column(Integer)


# ==============================
# コードマスタ
# ==============================
class CodeMaster(Base):
    __tablename__ = "code_master"

    code_type = Column(String, primary_key=True)
    code = Column(String, primary_key=True)
    value = Column(String)


class CodeTranslation(Base):
    __tablename__ = "code_translation"

    code_type = Column(String, primary_key=True)
    code = Column(String, primary_key=True)
    lang = Column(String, primary_key=True)

    label = Column(String)
    description = Column(Text)


# ==============================
# Trait
# ==============================
class Trait(Base):
    __tablename__ = "traits"

    trait_id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String, unique=True)

    category = Column(String)
    inherit_rate = Column(Float)
    mutation_rate = Column(Float)

    translations = relationship("TraitTranslation", back_populates="trait")


class TraitTranslation(Base):
    __tablename__ = "trait_translation"

    trait_id = Column(Integer, ForeignKey("traits.trait_id"), primary_key=True)
    lang = Column(String, primary_key=True)

    name = Column(String)
    description = Column(Text)

    trait = relationship("Trait", back_populates="translations")


# ==============================
# 国
# ==============================
class Country(Base):
    __tablename__ = "countries"

    country_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)

    climate = Column(String)
    track_bias = Column(String)

    owners = relationship("Owner", back_populates="country")
    trainers = relationship("Trainer", back_populates="country")


# ==============================
# オーナー
# ==============================
class Owner(Base):
    __tablename__ = "owners"

    __table_args__ = (
        Index("ix_owners_country_status", "country_id", "status"),
    )

    owner_id = Column(Integer, primary_key=True, autoincrement=True)

    name = Column(String)
    ideology = Column(String)
    ideology_strength = Column(Float)

    money = Column(Float)

    # 定年制: 年齢と個人差のある定年年齢。既存セーブは NULL のまま
    # 有効で、年末の人物世代交代時に補完される
    age = Column(Integer)
    retire_age = Column(Integer)
    status = Column(String, default="active")  # active / retired
    retired_year = Column(Integer)
    silk_color = Column(String)
    silk_pattern = Column(String)

    country_id = Column(Integer, ForeignKey("countries.country_id"))

    country = relationship("Country", back_populates="owners")
    horses = relationship("Horse", back_populates="owner")


# ==============================
# 調教師
# ==============================
class Trainer(Base):
    __tablename__ = "trainers"

    __table_args__ = (
        Index("ix_trainers_country_status", "country_id", "status"),
    )

    trainer_id = Column(Integer, primary_key=True, autoincrement=True)

    name = Column(String)

    skill = Column(String)
    personality = Column(String)

    reputation = Column(Float)

    age = Column(Integer)
    retire_age = Column(Integer)
    status = Column(String, default="active")  # active / retired
    retired_year = Column(Integer)
    silk_color = Column(String)
    silk_pattern = Column(String)

    country_id = Column(Integer, ForeignKey("countries.country_id"))

    country = relationship("Country", back_populates="trainers")
    horses = relationship("Horse", back_populates="trainer")


# ==============================
# 馬
# ==============================
class Horse(Base):
    __tablename__ = "horses"

    __table_args__ = (
        Index("ix_horses_status", "status"),
        Index("ix_horses_sex_status", "sex", "status"),
        Index("ix_horses_father", "father_id"),
        Index("ix_horses_mother", "mother_id"),
        Index("ix_horses_owner", "owner_id"),
        Index("ix_horses_trainer", "trainer_id"),
        Index("ix_horses_breeder", "breeder_id"),
        Index("ix_horses_status_birth", "status", "birth_year"),
    )

    horse_id = Column(Integer, primary_key=True, autoincrement=True)

    name = Column(String, index=True)

    birth_year = Column(Integer, index=True)

    sex = Column(String)   # male / female
    color = Column(String)

    speed = Column(Float)
    stamina = Column(Float)

    father_id = Column(Integer, ForeignKey("horses.horse_id"))
    mother_id = Column(Integer, ForeignKey("horses.horse_id"))

    owner_id = Column(Integer, ForeignKey("owners.owner_id"))
    trainer_id = Column(Integer, ForeignKey("trainers.trainer_id"))
    # 生産者（配合を決めた牧場）。既存馬は NULL のまま有効
    breeder_id = Column(Integer, ForeignKey("breeders.breeder_id"))

    status = Column(String)

    # 自己参照
    father = relationship("Horse", remote_side=[horse_id], foreign_keys=[father_id])
    mother = relationship("Horse", remote_side=[horse_id], foreign_keys=[mother_id])

    owner = relationship("Owner", back_populates="horses")
    trainer = relationship("Trainer", back_populates="horses")

    traits = relationship("HorseTrait", back_populates="horse")
    results = relationship("RaceResult", back_populates="horse")

    # 最終出走レース情報
    last_race_year = Column(Integer)
    last_race_month = Column(Integer)
    last_race_week = Column(Integer)

    fatigue = Column(Float, default=0.0)
    health = Column(Float, default=1.0)

    mental = Column(Float)  # 0〜1
    temper = Column(String)  # calm / normal / aggressive / fragile

    # スタート特性
    start_skill = Column(Float)
    # 折り合い
    control = Column(Float)

    # 走行スタイル
    running_style = Column(String)  # escape / front / stalk / close / versatile

    # 脚質適性（0〜1）
    front_affinity = Column(Float)   # 前で競馬が得意
    back_affinity = Column(Float)    # 後方競馬が得意

    # 受胎率特性（種牡馬・繁殖牝馬共通）。既存馬は NULL のまま有効で、
    # 繁殖シーズン時に生成して埋める。詳細は app/breeding/fertility.py
    fertility_base = Column(Float)     # ピーク時の基礎受胎率
    fertility_decline = Column(Float)  # ピーク後の年あたり低下率
    fertility_kind = Column(String)    # normal/evergreen/high/low/fragile

    # 成長特性（調教の個体差）。既存馬は NULL のまま有効で、
    # 調教時に生成して埋める。詳細は app/core/training.py
    growth_kind = Column(String)       # early(早熟)/normal/late(晩成)
    ceiling_speed = Column(Float)      # 個体ごとの到達上限（スピード）
    ceiling_stamina = Column(Float)    # 個体ごとの到達上限（スタミナ）
    growth_rate = Column(Float)        # 伸びやすさの個体差

    # 得意不得意（インブリードで対象馬から強く引き継がれる）
    preferred_distance = Column(Integer)   # 得意距離(m)
    surface_preference = Column(String)    # turf / dirt / both

    # 交換コードで外部世界から持ち込まれた馬の出身情報。
    # 自世界生まれは NULL。external_uid は二重取り込み防止の個体識別子。
    origin_world_name = Column(String)
    origin_world_id = Column(String)
    external_uid = Column(String, unique=True, index=True)
    imported_pedigree = Column(Text)  # JSON: 持ち込み血統ツリー


# ==============================
# 血統（5代）
# ==============================
class Pedigree(Base):
    __tablename__ = "pedigrees"

    horse_id = Column(Integer, ForeignKey("horses.horse_id"), primary_key=True)
    ancestor_id = Column(Integer, ForeignKey("horses.horse_id"), primary_key=True)

    generation = Column(Integer)  # 1〜5

    __table_args__ = (
        Index("idx_pedigree_horse", "horse_id"),
        Index("idx_pedigree_ancestor", "ancestor_id"),
    )


# ==============================
# Trait紐付け
# ==============================
class HorseTrait(Base):
    __tablename__ = "horse_traits"

    horse_id = Column(Integer, ForeignKey("horses.horse_id"), primary_key=True)
    trait_id = Column(Integer, ForeignKey("traits.trait_id"), primary_key=True)

    strength = Column(Float)

    horse = relationship("Horse", back_populates="traits")
    trait = relationship("Trait")


class TrainerTrait(Base):
    __tablename__ = "trainer_traits"

    trainer_id = Column(Integer, ForeignKey("trainers.trainer_id"), primary_key=True)
    trait_id = Column(Integer, ForeignKey("traits.trait_id"), primary_key=True)

    value = Column(Float)


class OwnerTrait(Base):
    __tablename__ = "owner_traits"

    owner_id = Column(Integer, ForeignKey("owners.owner_id"), primary_key=True)
    trait_id = Column(Integer, ForeignKey("traits.trait_id"), primary_key=True)

    value = Column(Float)


# ==============================
# レースマスタ
# ==============================
class Race(Base):
    __tablename__ = "races"

    __table_args__ = (
        Index("ix_races_country_grade", "country_id", "grade"),
    )

    race_id = Column(Integer, primary_key=True, autoincrement=True)

    name = Column(String, index=True)

    country_id = Column(Integer, ForeignKey("countries.country_id"))

    grade = Column(String)

    distance = Column(Integer)

    surface = Column(String)
    turn = Column(String)
    slope = Column(String)
    prize = Column(Float)   # 優勝賞金（初期設定 app/data/races.json）

    results = relationship("RaceResult", back_populates="race")


# ==============================
# レース開催
# ==============================
class RaceCalendar(Base):
    __tablename__ = "race_calendar"

    race_id = Column(Integer, ForeignKey("races.race_id"), primary_key=True)

    year = Column(Integer, primary_key=True)
    month = Column(Integer, primary_key=True)
    week = Column(Integer, primary_key=True)


# ==============================
# レース結果（超重要拡張）
# ==============================
class RaceResult(Base):
    __tablename__ = "race_results"

    __table_args__ = (
        Index("ix_race_results_year_rank", "year", "rank"),
        Index("ix_race_results_horse_year", "horse_id", "year"),
        Index("ix_race_results_race_rank_year",
              "race_id", "rank", "year"),
        Index("ix_race_results_owner", "owner_id"),
        Index("ix_race_results_trainer", "trainer_id"),
    )

    race_id = Column(Integer, ForeignKey("races.race_id"), primary_key=True)
    horse_id = Column(Integer, ForeignKey("horses.horse_id"), primary_key=True)

    year = Column(Integer, primary_key=True)  # ← 重要（履歴保持）
    month = Column(Integer, primary_key=True)
    week = Column(Integer, primary_key=True)

    rank = Column(Integer)
    time = Column(Float)
    prize = Column(Float)

    # 出走時点の馬主・調教師（表彰集計用スナップショット）。
    # 旧結果は NULL で、集計時は馬の現在の所属で代替する
    owner_id = Column(Integer, ForeignKey("owners.owner_id"))
    trainer_id = Column(Integer, ForeignKey("trainers.trainer_id"))

    race = relationship("Race", back_populates="results")
    horse = relationship("Horse", back_populates="results")


# ==============================
# 歴史ログ
# ==============================
class HistoricalEvent(Base):
    __tablename__ = "historical_events"

    __table_args__ = (
        Index("ix_historical_events_category_year",
              "category", "year"),
        Index("ix_historical_events_year_month",
              "year", "month", "week"),
    )

    event_id = Column(Integer, primary_key=True, autoincrement=True)

    year = Column(Integer, index=True)
    month = Column(Integer)
    week = Column(Integer)

    category = Column(String)
    description = Column(Text)


# ==============================
# 世代統計
# ==============================
class GenerationStat(Base):
    __tablename__ = "generation_stats"

    stat_id = Column(Integer, primary_key=True, autoincrement=True)

    year = Column(Integer, unique=True)

    avg_speed = Column(Float)
    avg_stamina = Column(Float)

    trend_distance = Column(Float)

    speed_ratio = Column(Float)
    stamina_ratio = Column(Float)
    balance_ratio = Column(Float)

# ==============================
# 出走登録
# ==============================
class RaceEntry(Base):
    __tablename__ = "race_entries"

    entry_id = Column(Integer, primary_key=True, autoincrement=True)

    race_id = Column(Integer, ForeignKey("races.race_id"), nullable=False)
    horse_id = Column(Integer, ForeignKey("horses.horse_id"), nullable=False)

    owner_id = Column(Integer, ForeignKey("owners.owner_id"), nullable=False)
    trainer_id = Column(Integer, ForeignKey("trainers.trainer_id"), nullable=False)

    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    week = Column(Integer, nullable=False)

    # 状態
    status = Column(String, default="entry", nullable=False)

    # 意思決定ログ
    expected_fitness = Column(Float)
    priority = Column(Float)

    # リスク
    risk = Column(Float)

    reason = Column(Text)

    horse = relationship("Horse")
    race = relationship("Race")

    __table_args__ = (
        UniqueConstraint(
            "race_id",
            "horse_id",
            "year",
            "month",
            "week",
            name="uq_entry"
        ),
        Index("ix_race_entries_horse", "horse_id"),
        Index("ix_race_entries_year", "year", "month", "week"),
        Index("ix_race_entries_owner", "owner_id"),
        Index("ix_race_entries_trainer", "trainer_id"),
    )

class GameState(Base):
    __tablename__ = "game_state"

    id = Column(Integer, primary_key=True)
    year = Column(Integer)
    month = Column(Integer)
    week = Column(Integer)

class Snapshot(Base):
    __tablename__ = "snapshots"

    __table_args__ = (
        Index("ix_snapshots_year", "year", "month", "week"),
    )

    snapshot_id = Column(Integer, primary_key=True, autoincrement=True)

    year = Column(Integer)
    month = Column(Integer)
    week = Column(Integer)

    data = Column(Text)  # JSON保存

# ==============================
# 生産者（配合を担う牧場）
# ==============================
class Breeder(Base):
    __tablename__ = "breeders"

    __table_args__ = (
        Index("ix_breeders_country_status",
              "country_id", "status"),
    )

    breeder_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, index=True)
    # stable 安定志向 / theory 理論派 / intuition 直観派 / gambler 勝負師
    personality = Column(String)
    money = Column(Float, default=500000)
    status = Column(String, default="active")  # active / bankrupt
    foals_bred = Column(Integer, default=0)
    wins = Column(Integer, default=0)
    prize_income = Column(Float, default=0.0)   # 生産者賞の累計
    expenses = Column(Float, default=0.0)       # 種付け料・維持費の累計
    country_id = Column(Integer, ForeignKey("countries.country_id"))
    founded_year = Column(Integer)
    bankrupt_year = Column(Integer)

    horses = relationship("Horse", backref="breeder")


class BreederFundHistory(Base):

    __table_args__ = (
        Index("ix_breeder_fund_history_breeder_year",
              "breeder_id", "year"),
    )
    """生産者の資金推移（年次）。破産ドラマを後から眺めるための記録。"""
    __tablename__ = "breeder_fund_history"

    history_id = Column(Integer, primary_key=True, autoincrement=True)
    breeder_id = Column(Integer, ForeignKey("breeders.breeder_id"), index=True)
    year = Column(Integer, index=True)
    money = Column(Float)
    prize_income = Column(Float, default=0.0)
    expenses = Column(Float, default=0.0)


class MatingRecord(Base):

    __table_args__ = (
        Index("ix_mating_records_breeder", "breeder_id"),
        Index("ix_mating_records_sire", "sire_id"),
        Index("ix_mating_records_dam", "dam_id"),
        Index("ix_mating_records_foal", "foal_id"),
        Index("ix_mating_records_year_breeder",
              "year", "breeder_id"),
    )
    """配合の記録。配合評価（インブリード/ニックス/系統活性）と
    繁殖イベントの結果（受胎可否・受胎率・不受胎返金）を残す。
    不受胎の年は foal_id が NULL のまま記録される。"""
    __tablename__ = "mating_records"

    mating_id = Column(Integer, primary_key=True, autoincrement=True)
    year = Column(Integer, index=True)
    breeder_id = Column(Integer, ForeignKey("breeders.breeder_id"))
    sire_id = Column(Integer, ForeignKey("horses.horse_id"))
    dam_id = Column(Integer, ForeignKey("horses.horse_id"))
    foal_id = Column(Integer, ForeignKey("horses.horse_id"))
    stud_fee = Column(Float)
    score = Column(Float)
    inbreeding_coefficient = Column(Float)
    nick_score = Column(Float)
    lineage_activity = Column(Float)
    # 繁殖（種付け）イベントの結果
    conceived = Column(Integer)              # 1=受胎 / 0=不受胎
    conception_probability = Column(Float)   # 種付け時点の推定受胎率
    sire_fertility = Column(Float)           # 種牡馬側の推定受胎率
    dam_fertility = Column(Float)            # 繁殖牝馬側の推定受胎率
    fee_refunded = Column(Float)             # 不受胎返金の額


class HallOfFameEntry(Base):
    """国ごとの表彰馬（殿堂）。年度末評価で基準を満たした馬を
    一度だけ記録する。category: active（現役G1 5勝以上）/
    sire（直子のG1勝20勝以上）/ broodmare（直子のG1勝7勝以上）。
    国は表彰時点の所属国（馬主の国）で記録する。"""
    __tablename__ = "hall_of_fame_entries"

    entry_id = Column(Integer, primary_key=True, autoincrement=True)
    horse_id = Column(Integer, ForeignKey("horses.horse_id"), index=True)
    # 人物の表彰（調教師・馬主のG1 15勝）。馬の表彰では NULL
    trainer_id = Column(Integer, ForeignKey("trainers.trainer_id"),
                        index=True)
    owner_id = Column(Integer, ForeignKey("owners.owner_id"), index=True)
    country_id = Column(Integer, ForeignKey("countries.country_id"))
    category = Column(String, index=True)
    achieved_year = Column(Integer, index=True)
    g1_wins = Column(Integer)
    criteria = Column(String)

    __table_args__ = (
        UniqueConstraint("horse_id", "category",
                         name="uq_hall_of_fame_horse_category"),
        UniqueConstraint("trainer_id", "category",
                         name="uq_hall_of_fame_trainer_category"),
        UniqueConstraint("owner_id", "category",
                         name="uq_hall_of_fame_owner_category"),
        Index("ix_hall_of_fame_country_category_year",
              "country_id", "category", "achieved_year"),
    )
