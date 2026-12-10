"""Staff accounts in the admin (Authentication and authorization > Users).

Managers add people and tick their roles. Django's own user page would also let anyone who can
edit accounts tick "Superuser status" and so give themselves everything, so for managers it shows
only what they need, and leaves superusers (the owner's account) out of their list entirely.
Who may open the admin follows from the role: Managers (and superusers) only.
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group, User

from .roles import MANAGER, ROLES

admin.site.unregister(User)


@admin.register(User)
class StaffUserAdmin(UserAdmin):
    list_display = ('username', 'full_name', 'role_names', 'is_active', 'last_login')
    list_filter = ('groups', 'is_active')
    ordering = ('first_name', 'username')

    manager_fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Person', {'fields': ('first_name', 'last_name')}),
        ('Access', {'fields': ('is_active', 'groups'),
                    'description': 'Roles decide which order moves this person can make on the staff board. '
                                   'Only Managers can open this admin panel. Untick "Active" to stop someone signing in.'}),
    )

    def get_fieldsets(self, request, obj=None):
        if obj is None or request.user.is_superuser:
            return super().get_fieldsets(request, obj)  # adding someone: username and password first
        return self.manager_fieldsets

    def get_queryset(self, request):
        qs = super().get_queryset(request).prefetch_related('groups')
        return qs if request.user.is_superuser else qs.filter(is_superuser=False)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == 'groups':
            kwargs['queryset'] = Group.objects.filter(name__in=ROLES).order_by('name')
            kwargs.setdefault('help_text', 'Front of house, Kitchen, Driver and/or Manager.')
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)  # the roles are saved here
        user = form.instance
        admin_access = user.is_superuser or user.groups.filter(name=MANAGER).exists()
        if user.is_staff != admin_access:
            user.is_staff = admin_access
            user.save(update_fields=['is_staff'])

    @admin.display(description='name', ordering='first_name')
    def full_name(self, obj):
        return obj.get_full_name()

    @admin.display(description='roles')
    def role_names(self, obj):
        return ', '.join(sorted(g.name for g in obj.groups.all() if g.name in ROLES)) or '—'
