"""
NBA Player Salary Valuation Engine
四种并行估值方法,输出区间而非单点
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional, Tuple
import json
import math
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "players.json"

# ============================================================
# 加载数据 + Provider 抽象 (Phase 2 可替换为爬虫实现)
# ============================================================

class DataProvider:
    """数据源抽象,MVP用快照,后续可替换"""
    def get_player(self, player_id_or_name: str) -> Optional[dict]: ...
    def all_players(self) -> List[dict]: ...
    def league_meta(self) -> dict: ...


class SnapshotProvider(DataProvider):
    def __init__(self, path: Path = DATA_PATH):
        with open(path, "r") as f:
            blob = json.load(f)
        self._meta = blob["_meta"]
        self._players = blob["players"]
        self._by_id = {p["id"]: p for p in self._players}
        self._by_name = {p["name"].lower(): p for p in self._players}

    def get_player(self, q: str) -> Optional[dict]:
        if not q: return None
        ql = q.lower().strip()
        if ql in self._by_id: return self._by_id[ql]
        if ql in self._by_name: return self._by_name[ql]
        # 模糊匹配
        for name, p in self._by_name.items():
            if ql in name or name in ql:
                return p
        # ID模糊
        for pid, p in self._by_id.items():
            if ql in pid or pid in ql:
                return p
        return None

    def all_players(self) -> List[dict]:
        return list(self._players)

    def league_meta(self) -> dict:
        return dict(self._meta)


# ============================================================
# 估值方法论
# ============================================================

@dataclass
class Valuation:
    method: str
    low: float
    mid: float
    high: float
    reasoning: str

    def to_dict(self):
        return asdict(self)


def method_dollar_per_win(player: dict, meta: dict) -> Valuation:
    """
    方法1: $/win 折算法
    用VORP和Win Shares估计球员对胜场的贡献,乘以联盟单胜场美元价值
    """
    vorp = player["advanced"]["vorp"]
    ws = player["advanced"]["win_shares"]
    # VORP换算胜场: 经验公式 wins_added ≈ VORP * 2.7 (per 82 games adjustment)
    vorp_wins = vorp * 2.7
    # 取VORP法和WS法的平均
    estimated_wins = (vorp_wins + ws) / 2

    # 当前市场单胜场价值约 $3.5M-$4M (基于工资帽和顶级球员合同推算)
    cap = meta["salary_cap"]
    dollars_per_win_low = 3_200_000
    dollars_per_win_mid = 3_700_000
    dollars_per_win_high = 4_300_000

    low = estimated_wins * dollars_per_win_low
    mid = estimated_wins * dollars_per_win_mid
    high = estimated_wins * dollars_per_win_high

    # 顶级球员市场存在"超新星溢价"——前5%球员能拿到超过线性$/win的合同
    if estimated_wins >= 12:
        low *= 1.15
        mid *= 1.20
        high *= 1.25

    reasoning = (
        f"VORP {vorp} → ~{vorp_wins:.1f} wins added; WS {ws} → 平均估算 {estimated_wins:.1f} 胜场。"
        f"按 $3.2M-$4.3M/win 折算"
        + ("(含超新星溢价 +20%)" if estimated_wins >= 12 else "")
    )
    return Valuation("$/Win Production", low, mid, high, reasoning)


# 角色定位的市场溢价/折价 (相对于纯生产力的乘数)
ROLE_PREMIUM = {
    "primary_creator_superstar": 1.10,
    "two_way_superstar": 1.15,
    "offensive_engine_superstar": 1.12,
    "two_way_wing_star": 1.08,
    "alpha_scorer": 1.05,
    "aging_superstar": 0.95,
    "elite_shooter_creator": 1.10,
    "elite_scorer_wing": 1.05,
    "unicorn_two_way_anchor": 1.20,
    "two_way_wing_secondary": 1.05,
    "elite_rim_protector": 1.05,
    "veteran_starting_pg": 0.92,
    "3d_combo_guard_plus": 1.10,
    "elite_3d_wing": 1.12,
    "veteran_two_way_pg": 1.00,
    "midrange_scorer_wing": 0.92,
    "scoring_combo_guard": 1.00,
    "two_way_point_forward": 1.10,
    "offensive_hub_center": 1.05,
    "elite_floor_general": 1.10,
    "playmaking_big": 1.02,
    "veteran_floor_spacer": 0.95,
    "elite_lead_guard": 1.05,
    "young_alpha_forward": 1.08,
    "scoring_forward": 0.92,
    "stretch_big_bench": 1.05,  # 稀缺性溢价
    "scoring_wing": 0.98,
    "playmaking_screen_big": 1.10,  # 角色稀缺
    "defensive_anchor_pf_playmaker": 1.08,
}


# 角色相似性分组 - 用于扩大archetype匹配池
ARCHETYPE_FAMILY = {
    "primary_creator_superstar": "superstar_creator",
    "two_way_superstar": "superstar_creator",
    "offensive_engine_superstar": "superstar_creator",
    "elite_shooter_creator": "superstar_creator",
    "two_way_wing_star": "star_wing",
    "elite_scorer_wing": "star_wing",
    "alpha_scorer": "star_wing",
    "young_alpha_forward": "star_wing",
    "aging_superstar": "veteran_star",
    "elite_lead_guard": "star_guard",
    "elite_floor_general": "star_guard",
    "two_way_point_forward": "star_wing",
    "scoring_combo_guard": "scoring_guard",
    "3d_combo_guard_plus": "secondary_guard",
    "two_way_wing_secondary": "starter_wing",
    "elite_3d_wing": "starter_wing",
    "scoring_wing": "starter_wing",
    "scoring_forward": "starter_forward",
    "midrange_scorer_wing": "starter_wing",
    "veteran_floor_spacer": "role_player_wing",
    "veteran_starting_pg": "veteran_guard",
    "veteran_two_way_pg": "veteran_guard",
    "elite_rim_protector": "elite_big",
    "unicorn_two_way_anchor": "elite_big",
    "offensive_hub_center": "starting_big",
    "playmaking_big": "starting_big",
    "playmaking_screen_big": "role_big",
    "stretch_big_bench": "role_big",
    "defensive_anchor_pf_playmaker": "elite_big",
}


def method_archetype_market(player: dict, meta: dict, all_players: List[dict]) -> Valuation:
    """
    方法2: 角色市场对比法 - 用archetype family扩大匹配池
    """
    archetype = player["role_archetype"]
    family = ARCHETYPE_FAMILY.get(archetype, archetype)

    # 优先精确匹配,不够再用family
    same_role = [p for p in all_players
                 if p["role_archetype"] == archetype and p["id"] != player["id"]]
    if len(same_role) < 2:
        same_role = [p for p in all_players
                     if ARCHETYPE_FAMILY.get(p["role_archetype"]) == family
                     and p["id"] != player["id"]]

    if same_role:
        # 排除新秀合同(扭曲市场价)
        market_pool = [p for p in same_role if p["contract"]["type"] != "rookie_scale"]
        if not market_pool: market_pool = same_role
        avg_aav = sum(p["contract"]["current_aav"] for p in market_pool) / len(market_pool)
    else:
        avg_aav = max(player["advanced"]["vorp"] * 7_000_000, meta["minimum_salary_2yr_vet"])
        market_pool = []

    premium = ROLE_PREMIUM.get(archetype, 1.0)
    base = avg_aav * premium

    if market_pool:
        avg_vorp = sum(p["advanced"]["vorp"] for p in market_pool) / len(market_pool)
        if avg_vorp > 0:
            production_ratio = player["advanced"]["vorp"] / avg_vorp
            base *= max(0.6, min(1.8, production_ratio))

    low = base * 0.85
    mid = base
    high = base * 1.15

    sample_size = len(market_pool)
    reasoning = (
        f"Archetype家族: {family}; 可比球员 {sample_size} 名,"
        f"平均AAV ${avg_aav/1e6:.1f}M;角色溢价 {premium:.2f}x;生产力相对调整 → ${base/1e6:.1f}M/年"
    )
    return Valuation("Archetype Market Comp", low, mid, high, reasoning)


def age_curve_multiplier(age: int, trajectory: str) -> float:
    """
    年龄曲线 - 给未来合同折现
    NBA球员典型曲线: 23-26上升, 27-29峰值, 30-32缓降, 33+加速衰退
    """
    base = 1.0
    if age <= 24: base = 1.10
    elif age <= 26: base = 1.05
    elif age <= 29: base = 1.00
    elif age <= 31: base = 0.95
    elif age <= 33: base = 0.85
    elif age <= 35: base = 0.75
    elif age <= 37: base = 0.65
    else: base = 0.55

    traj_adj = {
        "ascending_steep": 1.10,
        "ascending": 1.05,
        "peak": 1.00,
        "decline_gradual": 0.95,
        "decline": 0.85,
    }.get(trajectory, 1.0)

    return base * traj_adj


def method_age_curve_projection(player: dict, meta: dict) -> Valuation:
    """
    方法3: 年龄曲线投射法
    基于当前生产力,投射未来3-4年合同期内的平均价值
    """
    age = player["age"]
    trajectory = player["trajectory"]
    cur_vorp = player["advanced"]["vorp"]

    # 估算未来4年的平均VORP
    projected = []
    for year_offset in range(0, 4):
        future_age = age + year_offset
        mult = age_curve_multiplier(future_age, trajectory)
        projected.append(cur_vorp * mult)

    avg_future_vorp = sum(projected) / len(projected)
    # 用 $/win 折算未来平均价值
    estimated_wins = avg_future_vorp * 2.7
    avg_aav = estimated_wins * 3_700_000

    if avg_future_vorp >= 4:
        avg_aav *= 1.15  # 顶级球员溢价

    low = avg_aav * 0.85
    mid = avg_aav
    high = avg_aav * 1.18

    reasoning = (
        f"年龄 {age}, 走势 {trajectory}; 4年合同期投射VORP: "
        f"{[round(v,1) for v in projected]} → 平均 {avg_future_vorp:.2f} → ${avg_aav/1e6:.1f}M AAV"
    )
    return Valuation("Age-Curve Projection", low, mid, high, reasoning)


def method_risk_adjusted(player: dict, meta: dict, base_estimate: float) -> Valuation:
    """
    方法4: 风险调整法
    基于伤病风险、年龄、合同长度做综合折扣
    """
    risk = player["injury_risk"]
    age = player["age"]
    fit = player.get("team_fit_premium", 0)

    risk_mult = {"low": 1.00, "moderate": 0.92, "high": 0.82}.get(risk, 0.92)

    # 年龄风险层
    if age >= 35: risk_mult *= 0.92
    elif age >= 33: risk_mult *= 0.96

    # 长约风险:估值默认假设4年,若球员年龄+合同末期>34岁有额外风险
    end_age = age + 3
    if end_age >= 36: risk_mult *= 0.95

    fit_mult = 1.0 + fit  # 球队适配既可正可负

    adjusted = base_estimate * risk_mult * fit_mult

    low = adjusted * 0.85
    mid = adjusted
    high = adjusted * 1.10

    reasoning = (
        f"风险调整: 伤病{risk}({risk_mult:.2f}x), 球队适配{fit:+.2f}; "
        f"基线 ${base_estimate/1e6:.1f}M → 调整后 ${adjusted/1e6:.1f}M"
    )
    return Valuation("Risk & Fit Adjusted", low, mid, high, reasoning)


# ============================================================
# 综合评估
# ============================================================

@dataclass
class PlayerValuation:
    player: dict
    methods: List[Valuation]
    consensus_low: float
    consensus_mid: float
    consensus_high: float
    standard_max: float
    supermax: float
    current_aav: float
    surplus_value: float
    contract_grade: str
    notes: List[str]

    def to_dict(self):
        d = {
            "player": self.player,
            "methods": [m.to_dict() for m in self.methods],
            "consensus": {
                "low": self.consensus_low,
                "mid": self.consensus_mid,
                "high": self.consensus_high,
            },
            "cap_context": {
                "standard_max": self.standard_max,
                "supermax": self.supermax,
                "current_aav": self.current_aav,
                "surplus_value": self.surplus_value,
                "contract_grade": self.contract_grade,
            },
            "notes": self.notes,
        }
        return d


def estimate_max_salary(player: dict, meta: dict) -> Tuple[float, float]:
    """
    根据资历估算该球员可签的最高顶薪,返回 (标准顶薪, supermax上限)
    Supermax (Designated Veteran Extension): 7+年资历 + 全联盟队/MVP/DPOY 等 → 最高35%
    """
    yrs = player["years_exp"]
    cap = meta["salary_cap"]
    if yrs <= 6: tier = meta["max_salary_tiers"]["0_6_years"]
    elif yrs <= 9: tier = meta["max_salary_tiers"]["7_9_years"]
    else: tier = meta["max_salary_tiers"]["10_plus_years"]
    standard_max = cap * tier
    # supermax对7+年球员开放,等于35%顶
    supermax = cap * meta["max_salary_tiers"]["10_plus_years"] if yrs >= 7 else standard_max
    return standard_max, supermax


def grade_contract(surplus_pct: float) -> str:
    """合同性价比评级"""
    if surplus_pct > 0.30: return "A+ (Massive Bargain)"
    if surplus_pct > 0.15: return "A (Bargain)"
    if surplus_pct > 0.05: return "B+ (Slightly Below Market)"
    if surplus_pct > -0.05: return "B (Fair Value)"
    if surplus_pct > -0.15: return "C (Slightly Overpaid)"
    if surplus_pct > -0.30: return "D (Overpaid)"
    return "F (Severely Overpaid)"


def evaluate_player(player_id_or_name: str, provider: DataProvider) -> Optional[PlayerValuation]:
    player = provider.get_player(player_id_or_name)
    if not player: return None

    meta = provider.league_meta()
    all_players = provider.all_players()

    v1 = method_dollar_per_win(player, meta)
    v2 = method_archetype_market(player, meta, all_players)
    v3 = method_age_curve_projection(player, meta)
    base = (v1.mid + v2.mid + v3.mid) / 3
    v4 = method_risk_adjusted(player, meta, base)

    methods = [v1, v2, v3, v4]

    # 综合区间:取四种方法的低中高的平均
    consensus_low = sum(m.low for m in methods) / len(methods)
    consensus_mid = sum(m.mid for m in methods) / len(methods)
    consensus_high = sum(m.high for m in methods) / len(methods)

    current = player["contract"]["current_aav"]

    # 顶薪天花板约束 - 区分标准顶薪和supermax
    standard_max, supermax = estimate_max_salary(player, meta)
    # 评估的"理论价值"不被顶薪压制(让用户看清真实价值),但显示cap context
    # 仅在low端做地板,high端可以超过顶薪以体现"超出顶薪的价值"

    # 最低薪地板
    floor = meta["minimum_salary_2yr_vet"]
    consensus_low = max(consensus_low, floor)
    consensus_mid = max(consensus_mid, floor)
    consensus_high = max(consensus_high, floor)

    surplus = consensus_mid - current
    surplus_pct = surplus / consensus_mid if consensus_mid > 0 else 0
    grade = grade_contract(surplus_pct)

    notes = []
    if consensus_mid > supermax:
        notes.append(f"💎 真实价值超过supermax顶薪上限(${supermax/1e6:.1f}M)— 任何合同都是溢出价值")
    elif consensus_mid > standard_max:
        notes.append(f"⚡ 估值在标准顶薪($${standard_max/1e6:.1f}M)与supermax(${supermax/1e6:.1f}M)之间")
    if player["contract"]["type"] == "rookie_scale":
        notes.append("⚠ 该球员仍在新秀合同期,实际价值远高于现合同 — 续约时面临巨额涨薪")
    if player["age"] >= 33:
        notes.append("⚠ 年龄风险:33岁以上球员长约衰退风险大,建议合同年限≤2-3年")
    if player["injury_risk"] == "high":
        notes.append("⚠ 伤病风险高:建议合同含激励条款或缩短年限")
    if player.get("team_fit_premium", 0) >= 0.10:
        notes.append("✓ 球队体系/角色高度适配:溢价已计入估值")
    if player["contract"]["player_option_year"]:
        notes.append(f"📋 现合同含球员选项(第{player['contract']['player_option_year']}年)")

    return PlayerValuation(
        player=player,
        methods=methods,
        consensus_low=consensus_low,
        consensus_mid=consensus_mid,
        consensus_high=consensus_high,
        standard_max=standard_max,
        supermax=supermax,
        current_aav=current,
        surplus_value=surplus,
        contract_grade=grade,
        notes=notes,
    )


# ============================================================
# 自检测试
# ============================================================
if __name__ == "__main__":
    p = SnapshotProvider()
    for name in ["Jokic", "Wembanyama", "Klay", "Brunson"]:
        result = evaluate_player(name, p)
        if result:
            print(f"\n=== {result.player['name']} ===")
            print(f"现合同 AAV: ${result.current_aav/1e6:.1f}M")
            print(f"估值区间: ${result.consensus_low/1e6:.1f}M - ${result.consensus_high/1e6:.1f}M (中位 ${result.consensus_mid/1e6:.1f}M)")
            print(f"性价比: {result.contract_grade}")
            for m in result.methods:
                print(f"  · {m.method}: ${m.low/1e6:.1f}M-${m.high/1e6:.1f}M — {m.reasoning}")
