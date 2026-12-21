"""Find brothers and sisters and work out the automatic sibling discount.

Students are siblings when they share a guardian phone number (last 9 digits,
so 024 123 4567 and +233 24 123 4567 match) or e-mail, or when the bursar has
given them the same family code. Only active, enrolled students count, and a
student marked "exclude" is left out. The first child (eldest, or the one with
the highest fees, as set in finance settings) pays full fees; the sibling
discount rules say what the second, third and later children get.
"""
import re
from decimal import Decimal

Z = Decimal('0')


def _phone_key(phone):
    digits = re.sub(r'\D', '', phone or '')
    return f'p:{digits[-9:]}' if len(digits) >= 9 else None


def _email_key(email):
    email = (email or '').strip().lower()
    return f'e:{email}' if '@' in email else None


class FamilyIndex:
    """Families of the whole school, built once and reused while billing many students."""

    def __init__(self, order=None):
        from billing.models import FamilyLink
        from finance.models import FinanceSettings
        from students.models import Guardian, Student
        self.order = order or FinanceSettings.get().sibling_order
        links = {l.student_id: l for l in FamilyLink.objects.all()}
        self.excluded = {sid for sid, l in links.items() if l.exclude}
        students = {s.id: s for s in Student.objects.filter(is_active=True, stage='enrolled')
                    .select_related('school_class') if s.id not in self.excluded}
        self.students = students
        parent = {}

        def find(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for sid in students:
            find(('s', sid))
        for sid, phone, email in Guardian.objects.filter(student_id__in=students.keys()).values_list(
                'student_id', 'phone', 'email'):
            for key in (_phone_key(phone), _email_key(email)):
                if key:
                    union(('s', sid), ('k', key))
        for sid, l in links.items():
            if sid in students and l.family_code.strip():
                union(('s', sid), ('k', 'c:' + l.family_code.strip().lower()))
        groups = {}
        for sid in students:
            groups.setdefault(find(('s', sid)), []).append(sid)
        self._fee_totals = None
        self.family_of = {}
        self.families = []
        for members in groups.values():
            if len(members) < 2:
                continue
            ordered = sorted(members, key=self._sort_key)
            self.families.append(ordered)
            for sid in ordered:
                self.family_of[sid] = ordered

    def fee_total(self, sid):
        if self._fee_totals is None:
            from billing.models import FeeItem, StudentFeeItem
            from billing.services import fee_items_for
            items = list(FeeItem.objects.filter(is_active=True))
            opted = {}
            for s, f in StudentFeeItem.objects.values_list('student_id', 'fee_item_id'):
                opted.setdefault(s, set()).add(f)
            self._fee_totals = {}
            for s_id in self.students:
                st = self.students[s_id]
                self._fee_totals[s_id] = sum((f.amount for f in fee_items_for(st, items, opted.get(s_id, set()))), Z)
        return self._fee_totals.get(sid, Z)

    def _sort_key(self, sid):
        s = self.students[sid]
        eldest = (s.date_of_birth is None, s.date_of_birth or s.admission_date, s.admission_date, s.admission_no)
        if self.order == 'highest_fee':
            return (-self.fee_total(sid),) + eldest
        return eldest

    def position(self, sid):
        """(child number, family size); (1, 1) for a student with no siblings at school."""
        fam = self.family_of.get(sid)
        if not fam:
            return 1, 1
        return fam.index(sid) + 1, len(fam)


def rule_for(position, rules=None):
    from billing.models import SiblingDiscountRule
    if position < 2:
        return None
    rules = rules if rules is not None else list(SiblingDiscountRule.objects.filter(is_active=True))
    best = None
    for r in rules:
        if r.is_active and r.child_number <= position and (best is None or r.child_number > best.child_number):
            best = r
    return best


def discount_base(lines, rule):
    """Fee lines the sibling discount is worked on (fee items only, not fines)."""
    total = Z
    for l in lines:
        if not l.fee_item_id:
            continue
        if rule.applies_to == 'tuition' and l.fee_item.category != 'tuition':
            continue
        total += l.amount * l.quantity
    return total


def sibling_discount_for(student, lines, index=None, rules=None):
    from billing.models import SiblingDiscountRule
    rules = rules if rules is not None else list(SiblingDiscountRule.objects.filter(is_active=True))
    if not rules:
        return Z
    index = index or FamilyIndex()
    pos, _size = index.position(student.id)
    rule = rule_for(pos, rules)
    if not rule:
        return Z
    return rule.amount_for(discount_base(lines, rule))
