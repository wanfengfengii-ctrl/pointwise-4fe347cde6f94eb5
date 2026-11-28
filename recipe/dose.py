from dataclasses import dataclass

from darkroom_http import Problem


ZONES = ('left', 'right')
MAX_GRIDS = (1 << 63) - 1


@dataclass(frozen=True)
class ZoneDose:
    left: int = 0
    right: int = 0

    def at(self, zone):
        return self.left if validate_zone(zone) == 'left' else self.right

    @classmethod
    def limits(cls, value):
        if not isinstance(value, dict) or value.keys() != set(ZONES):
            raise Problem(400, 'invalid_limits', '必须给出左、右两个分区上限')
        return cls(*(validate_grids(value[zone], f'{zone} 上限') for zone in ZONES))


def validate_grids(value, name='格数'):
    if type(value) is not int or not 1 <= value <= MAX_GRIDS:
        raise Problem(400, 'invalid_grids', f'{name} 必须是正整数格')
    return value


def validate_zone(zone):
    if zone not in ZONES:
        raise Problem(400, 'invalid_zone', '分区必须是 left 或 right')
    return zone


def add_zone_dose(current, zone, grids):
    validate_zone(zone)
    validate_grids(grids)
    return ZoneDose(current.left + (grids if zone == 'left' else 0),
                    current.right + (grids if zone == 'right' else 0))


def exceeded_zones(current, limits):
    return [zone for zone in ZONES if current.at(zone) > limits.at(zone)]
