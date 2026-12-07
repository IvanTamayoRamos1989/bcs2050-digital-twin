"""Lluvia de diseno: Gumbel por momentos, relacion de Bell (1969) e interpolacion log-log para 3-12 h."""
import math
import statistics

T_RET = (2, 5, 10, 25, 50, 100)
DUR_MIN = (5, 10, 15, 30, 60, 120, 180, 360, 720, 1440)


def bell(t_min: float) -> float:
    """P(t)/P(60) para 5 <= t <= 120 min."""
    return 0.54 * t_min ** 0.25 - 0.50


def gumbel_kt(T: float) -> float:
    """Factor de frecuencia de Gumbel (momentos)."""
    return -(math.sqrt(6) / math.pi) * (0.5772 + math.log(math.log(T / (T - 1))))


def p60_desde_i30(i30_mm_h: float) -> float:
    """Lluvia de 60 min a partir de la intensidad maxima de 30 min (via Bell)."""
    return (i30_mm_h * 0.5) / bell(30)


def tabla_idf(p24_anuales, r_1h_24h: float, t_ret=T_RET, duraciones=DUR_MIN) -> list:
    """Filas {periodo_retorno_anios, duracion_min, lluvia_mm, intensidad_mm_h}."""
    m, s = statistics.mean(p24_anuales), statistics.stdev(p24_anuales)
    filas = []
    for T in t_ret:
        p24 = m + gumbel_kt(T) * s
        p60 = r_1h_24h * p24
        p120 = bell(120) * p60
        for d in duraciones:
            if d <= 120:
                pd_ = bell(d) * p60
            elif d < 1440:
                pd_ = math.exp(math.log(p120) + (math.log(p24) - math.log(p120)) *
                               (math.log(d) - math.log(120)) / (math.log(1440) - math.log(120)))
            else:
                pd_ = p24
            filas.append(dict(periodo_retorno_anios=T, duracion_min=d, lluvia_mm=round(pd_, 2),
                              intensidad_mm_h=round(pd_ / (d / 60), 2)))
    return filas
