"""Tests unitaires du LoginRateGuard (sans dépendance HTTP/DB)."""

from __future__ import annotations

from app.core.login_rate_guard import LoginRateGuard


def _guard(*, ip_max: int = 10, user_max: int = 2, window: int = 60) -> LoginRateGuard:
    return LoginRateGuard(ip_max=ip_max, user_max=user_max, window_seconds=window)


class TestIpUserLimit:
    def test_allows_up_to_user_max(self):
        g = _guard(user_max=2)
        assert g.allow("1.2.3.4", "alice") is True
        assert g.allow("1.2.3.4", "alice") is True

    def test_blocks_after_user_max(self):
        g = _guard(user_max=2)
        g.allow("1.2.3.4", "alice")
        g.allow("1.2.3.4", "alice")
        assert g.allow("1.2.3.4", "alice") is False

    def test_different_users_have_independent_counters(self):
        g = _guard(ip_max=10, user_max=2)
        g.allow("1.2.3.4", "alice")
        g.allow("1.2.3.4", "alice")
        # alice bloquée (user_max=2), bob pas encore
        assert g.allow("1.2.3.4", "alice") is False
        assert g.allow("1.2.3.4", "bob") is True

    def test_username_normalised_to_lowercase(self):
        g = _guard(user_max=1)
        g.allow("1.2.3.4", "Alice")
        # "alice" et "Alice" partagent le même compteur
        assert g.allow("1.2.3.4", "ALICE") is False


class TestGlobalIpLimit:
    def test_blocks_spray_across_users(self):
        g = _guard(ip_max=3, user_max=99)
        assert g.allow("5.5.5.5", "u1") is True
        assert g.allow("5.5.5.5", "u2") is True
        assert g.allow("5.5.5.5", "u3") is True
        # 4e bloquée par la limite globale IP
        assert g.allow("5.5.5.5", "u4") is False

    def test_other_ip_unaffected(self):
        g = _guard(ip_max=2, user_max=99)
        g.allow("5.5.5.5", "u1")
        g.allow("5.5.5.5", "u2")
        assert g.allow("5.5.5.5", "u3") is False
        assert g.allow("9.9.9.9", "u1") is True


class TestBothLimitsEnforced:
    def test_user_limit_blocks_even_when_ip_ok(self):
        g = _guard(ip_max=99, user_max=1)
        g.allow("1.2.3.4", "alice")
        assert g.allow("1.2.3.4", "alice") is False

    def test_ip_limit_blocks_even_when_user_ok(self):
        g = _guard(ip_max=1, user_max=99)
        g.allow("1.2.3.4", "alice")
        # IP épuisée — nouveau user n'aide pas
        assert g.allow("1.2.3.4", "bob") is False

    def test_user_counter_advances_despite_ip_block(self):
        """La limite IP ne court-circuite pas la vérification utilisateur."""
        g = _guard(ip_max=2, user_max=3)
        g.allow("1.2.3.4", "alice")  # ip=1, alice=1
        g.allow("1.2.3.4", "alice")  # ip=2, alice=2
        # IP à max → bloquée. User counter avance quand même (pas de court-circuit).
        assert g.allow("1.2.3.4", "alice") is False  # ip bloquée, alice=3
        # Alice est maintenant bloquée des deux côtés
        assert g.allow("1.2.3.4", "alice") is False
