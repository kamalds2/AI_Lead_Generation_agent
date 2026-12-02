"""Deterministic Post-Call Qualification Rule Evaluator (Spec 5).
Safely parses and evaluates campaign conditional expressions against extracted lead data without using unsafe python eval().
"""

from __future__ import annotations
import ast
import operator
from typing import Dict, Any, Tuple
from src.config.schema import CampaignConfig


class SafeExpressionEvaluator:
    """Safe AST evaluator for conditional logic expressions (e.g. 'bill >= 3000 AND property != \"apartment\"')."""

    OPS = {
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Gt: operator.gt,
        ast.GtE: operator.ge,
        ast.In: lambda a, b: a in b,
        ast.NotIn: lambda a, b: a not in b,
    }

    @classmethod
    def evaluate(cls, expression: str, context: Dict[str, Any]) -> bool:
        if not expression or not expression.strip():
            return True

        # Pre-process expressions: replace AND / OR with and / or
        clean_expr = expression.replace(" AND ", " and ").replace(" OR ", " or ")

        try:
            tree = ast.parse(clean_expr, mode="eval")
            return bool(cls._eval_node(tree.body, context))
        except Exception:
            return False

    @classmethod
    def _eval_node(cls, node: ast.AST, context: Dict[str, Any]) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.Name):
            # Lookup variable from context; if missing, return None
            val = context.get(node.id)
            # Case insensitive match if needed
            if val is None:
                for k, v in context.items():
                    if k.lower() == node.id.lower():
                        return v
            return val
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not cls._eval_node(node.operand, context)
        elif isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(cls._eval_node(val, context) for val in node.values)
            elif isinstance(node.op, ast.Or):
                return any(cls._eval_node(val, context) for val in node.values)
        elif isinstance(node, ast.Compare):
            left = cls._eval_node(node.left, context)
            for op, comparator in zip(node.ops, node.comparators):
                right = cls._eval_node(comparator, context)
                op_func = cls.OPS.get(type(op))
                if not op_func:
                    return False
                # Handle numeric comparisons when types differ
                try:
                    if isinstance(right, (int, float)) and isinstance(left, str):
                        left = float(left)
                    elif isinstance(left, (int, float)) and isinstance(right, str):
                        right = float(right)
                except Exception:
                    pass

                if not op_func(left, right):
                    return False
            return True
        return False


class RuleEvaluator:
    """Evaluates post-call campaign rules to determine lead qualification status and next actions."""

    @classmethod
    def evaluate_call(
        cls, campaign: CampaignConfig, extracted_data: Dict[str, Any], call_status: str
    ) -> Tuple[str, Dict[str, Any]]:
        """Returns (qualification_result, action_metadata)"""

        # Handle voicemail or busy
        if call_status in ("voicemail", "busy", "no_answer"):
            action = campaign.post_call_actions.on_voicemail_or_busy
            return "voicemail_or_busy", {
                "next_step": action.next_step if action else "schedule_retry",
                "retry_delay_minutes": action.retry_delay_minutes if action else 180,
                "max_retries": action.max_retries if action else 3,
            }

        # Check qualification rule
        qual_rule = campaign.post_call_actions.on_qualified
        if qual_rule and qual_rule.condition:
            is_qualified = SafeExpressionEvaluator.evaluate(qual_rule.condition, extracted_data)
            if is_qualified:
                return "qualified", {
                    "next_step": qual_rule.next_step,
                    "webhook_url": qual_rule.webhook_url,
                    "send_sms_confirmation": qual_rule.send_sms_confirmation,
                }

        # Check disqualification rule
        disqual_rule = campaign.post_call_actions.on_disqualified
        if disqual_rule and disqual_rule.condition:
            is_disqualified = SafeExpressionEvaluator.evaluate(disqual_rule.condition, extracted_data)
            if is_disqualified:
                return "disqualified", {
                    "next_step": disqual_rule.next_step,
                    "reason": disqual_rule.reason or "Criteria not met",
                }

        # If mandatory schema fields are missing, mark as incomplete
        missing_fields = []
        for field in campaign.data_extraction_schema:
            if field.required and field.field_name not in extracted_data:
                missing_fields.append(field.field_name)

        if missing_fields:
            return "incomplete", {"missing_fields": missing_fields}

        return "reviewed", {"next_step": "log_record"}
