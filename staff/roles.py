"""Staff roles, and which order moves each one may make.

Roles are Django groups, ticked on each person's account in the admin (Authentication > Users).
Someone can have more than one. Superusers (the owner's account) can do everything.

Each role makes the forward moves listed in MOVES, and can undo them (the same step backwards),
so a mis-tap can be put right by whoever made it. Managers can make any move.
"""
from orders.models import Order

FRONT_OF_HOUSE, KITCHEN, DRIVER, MANAGER = 'Front of house', 'Kitchen', 'Driver', 'Manager'
ROLES = [FRONT_OF_HOUSE, KITCHEN, DRIVER, MANAGER]

S = Order.Status
MOVES = {
    FRONT_OF_HOUSE: {(S.NEW, S.CONFIRMED), (S.NEW, S.CANCELLED), (S.CONFIRMED, S.CANCELLED), (S.READY, S.COMPLETED)},
    KITCHEN: {(S.CONFIRMED, S.PREPARING), (S.PREPARING, S.READY)},
    DRIVER: {(S.READY, S.OUT_FOR_DELIVERY), (S.OUT_FOR_DELIVERY, S.COMPLETED)},
}

# what managers can do in the admin, besides moving orders: run the menu, see orders, set the
# delivery fee, add or change staff accounts (but not superusers: see staff/admin.py), and unlock
# someone locked out by too many wrong passwords (deleting their axes access attempt)
MANAGER_PERMISSIONS = [
    ('menu', 'category', ['add', 'change', 'delete', 'view']),
    ('menu', 'menuitem', ['add', 'change', 'delete', 'view']),
    ('orders', 'order', ['change', 'view']),
    ('orders', 'orderitem', ['view']),
    ('orders', 'orderevent', ['view']),
    ('orders', 'shopsettings', ['change', 'view']),
    ('auth', 'user', ['add', 'change', 'view']),
    ('auth', 'group', ['view']),
    ('axes', 'accessattempt', ['view', 'delete']),
]


# The staff screens, in sidebar order, and who may open each. Someone with several roles sees
# every screen any of their roles gives them; the first one listed is where they land.
PAGES = [
    # (url name,          label,        roles)
    ('staff-dashboard',  'Dashboard',  {MANAGER}),
    ('staff-orders-board', 'Orders',   {FRONT_OF_HOUSE, MANAGER}),
    ('staff-new-order',  'New order',  {FRONT_OF_HOUSE, MANAGER}),
    ('staff-kitchen',    'Kitchen',    {KITCHEN, MANAGER}),
    ('staff-deliveries', 'Deliveries', {DRIVER, MANAGER}),
    ('staff-history',    'All orders', {MANAGER}),
]


def pages_for(user):
    """The url names of the screens this person may open, in sidebar order."""
    roles = roles_of(user)
    return [name for name, _, allowed in PAGES if roles & allowed]


def may_open(user, page):
    return page in pages_for(user)


def sees_contact(user, order):
    """May this person see the customer's phone number and address?

    Front of house and managers deal with customers; drivers need them for the orders they take
    out. The kitchen only needs what to cook.
    """
    roles = roles_of(user)
    if roles & {FRONT_OF_HOUSE, MANAGER}:
        return True
    return DRIVER in roles and order.fulfilment == Order.Fulfilment.DELIVERY


def roles_of(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    if user.is_superuser:
        return set(ROLES)
    if not hasattr(user, '_staff_roles'):  # asked many times per request: look it up once
        user._staff_roles = set(user.groups.filter(name__in=ROLES).values_list('name', flat=True))
    return user._staff_roles


def is_staff_member(user):
    return bool(roles_of(user))


def flow(order):
    """The stages an order goes through, in order."""
    if order.fulfilment == Order.Fulfilment.DELIVERY:
        return [S.NEW, S.CONFIRMED, S.PREPARING, S.READY, S.OUT_FOR_DELIVERY, S.COMPLETED]
    return [S.NEW, S.CONFIRMED, S.PREPARING, S.READY, S.COMPLETED]


def steps(order):
    """The moves the board offers for an order, whoever is looking: (to, forward or not)."""
    if order.status == S.CANCELLED:
        return [(S.NEW, False)]  # restore
    stages = flow(order)
    at = stages.index(order.status)
    found = []
    if at + 1 < len(stages):
        found.append((stages[at + 1], True))
    if at > 0:
        found.append((stages[at - 1], False))
    found.append((S.CANCELLED, True))
    return found


def allowed_moves(user, order):
    """The stages this person may move this order to right now."""
    roles = roles_of(user)
    if MANAGER in roles:
        return [to for to, _ in steps(order)]
    pairs = set().union(*(MOVES.get(role, set()) for role in roles)) if roles else set()
    allowed = []
    for to, forward in steps(order):
        if (forward and (order.status, to) in pairs) or (not forward and (to, order.status) in pairs):
            allowed.append(to)
    return allowed


def ensure_roles(**kwargs):
    """Create the role groups and give Managers their permissions. Runs after every `migrate`."""
    from django.contrib.auth.models import Group, Permission

    for name in ROLES:
        Group.objects.get_or_create(name=name)
    manager = Group.objects.get(name=MANAGER)
    for app, model, actions in MANAGER_PERMISSIONS:
        perms = Permission.objects.filter(content_type__app_label=app, content_type__model=model,
                                          codename__in=[f'{a}_{model}' for a in actions])
        manager.permissions.add(*perms)
