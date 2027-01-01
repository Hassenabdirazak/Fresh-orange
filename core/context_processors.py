from .models import SystemSetting, current_stock_kg, user_can, user_is_admin

def business_context(request):
    user = getattr(request, 'user', None)
    ctx = {'business': SystemSetting.get_solo(), 'is_admin_user': user_is_admin(user)}
    if user and user.is_authenticated:
        ctx['perms_map'] = {m: user_can(user, m) for m in
                            ['farmers','loans','repayments','sales','trucks','truck_payments','inventory','finance','reports']}
        try:
            stock = current_stock_kg()
            ctx['current_stock'] = stock
            ctx['low_stock'] = stock <= ctx['business'].low_stock_threshold_kg
        except Exception:
            ctx['current_stock'] = None; ctx['low_stock'] = False
    return ctx
