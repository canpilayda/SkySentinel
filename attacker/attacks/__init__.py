"""Saldırı sınıfları. Her biri attacks.base.Attack'tan türer."""
from attacker.attacks.base import Attack, NoAttack
from attacker.attacks.eavesdrop import Eavesdrop
from attacker.attacks.replay import Replay
from attacker.attacks.forge import Forge
from attacker.attacks.tamper import Tamper
from attacker.attacks.jamming import Jamming

REGISTRY: dict[str, type[Attack]] = {
    "none": NoAttack,
    "eavesdrop": Eavesdrop,
    "replay": Replay,
    "forge": Forge,
    "tamper": Tamper,
    "jamming": Jamming,
}

__all__ = ["Attack", "NoAttack", "REGISTRY"]
