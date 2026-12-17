from decimal import ROUND_HALF_UP, Decimal
from typing import ClassVar

from app.core.exceptions import ApplicationError


def validate_answers(schema: dict, answers: dict) -> dict:
    """
    按模板取值，同时支持点分字段和嵌套对象。
    # 嵌套格式：{"insured": {"age": 25}}
    # 点分格式：{ "insured.age": 25 }
    """
    values = {}
    for field in schema["fields"]:
        key, label = field["key"], field["label"]
        value = answers.get(key)
        
        # 点分格式
        if key not in answers:
            value = answers
            for part in key.split("."):
                value = value.get(part) if isinstance(value, dict) else None

        # 默认基础版
        if key == "plan_code" and value is None and key not in answers:
            value = "basic"
        # 检查必填字段
        if value is None or value == "":
            if field.get("required"):
                raise ApplicationError(400, "MISSING_PRICING_PARAMS", f"请填写{label}")
            continue

        if field["type"] in ("integer", "money", "number"):
            # 格式正确但是不是数值，直接类型转换
            if isinstance(value, str) and value.isdecimal():
                value = int(value)
            # 格式不正确报错
            if type(value) not in (int, float) or (field["type"] == "integer" and type(value) is not int):
                raise ApplicationError(400, "INVALID_PRICING_PARAMS", f"{label}格式不正确")
            # 验证取值范围
            if not field.get("min", value) <= value <= field.get("max", value):
                raise ApplicationError(400, "INVALID_PRICING_PARAMS", f"{label}超出范围")

        # 检查是可选值
        options = schema[field["options_ref"]] if "options_ref" in field else field.get("options")
        if options:
            choices = [o["value"] if isinstance(o, dict) else o for o in options]
            if value not in choices:
                raise ApplicationError(400, "INVALID_PRICING_PARAMS", f"{label}选项无效")
            value = choices[choices.index(value)]
        
        values[key] = value
    return values


class MockPricingAdapter:
    """教学试算，所有乘法完成后再四舍五入到分。"""

    factors: ClassVar[dict[str, str]] = {
        "insured.gender": "gender_factor",
        "insured.social_security": "social_security_factor",
        "coverage.deductible": "deductible_factor",
        "insured.occupation_class": "occupation_factor",
    }

    def calculate(self, config: dict, values: dict) -> Decimal:
        try:
            # 获取基础保费
            premium = Decimal(str(config["base_premium_by_plan"][values["plan_code"]]))
            # 乘年龄系数：年龄需要额外判断范围
            if "insured.age" in values:
                age = values["insured.age"]
                band = next(b for b in config["age_factor"] if b["min"] <= age <= b["max"])
                premium *= Decimal(str(band["factor"]))
            # 乘其他系数：社保有无、性别都是具体值，可以直接保存字典
            for key, factor in self.factors.items():
                if key in values:
                    premium *= Decimal(str(config[factor][str(values[key])]))
            # 根据保额调整保费
            if config.get("coverage_factor_enabled"):
                premium *= Decimal(str(values["coverage.coverage_amount"])) / Decimal(
                    str(config["coverage_unit"])
                )
        except (KeyError, StopIteration, ArithmeticError) as exc:
            raise ApplicationError(500, "INVALID_PRICING_CONFIG", "试算配置不完整") from exc
        # 四舍五入保留两位小数
        return premium.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
