"""Convergencia del simulador real frente a la solución continua de Neumann."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any
import math
import numpy as np

from .analytical import calculate_rmse, analytical_solution
from .verification import validate_config


def _box_reference(shape, lengths, D, time, initial):
    """Solución separable para una caja caliente centrada, mediante Fourier.

    Se suman modos hasta que la envolvente de decaimiento sea < 1e-15.
    La serie se evalúa en centros de celda; t=0 no se usa para estimar orden.
    """
    axes = []
    for n, L, width in zip(shape, lengths, initial['hot_region_size']):
        x = (np.arange(n) + 0.5) / n
        lo, hi = (1-width/L)/2, (1+width/L)/2
        if time == 0:
            axes.append(((x >= lo) & (x < hi)).astype(float))
            continue
        decay = D * np.pi**2 * time / L**2
        cutoff = max(1, math.ceil(math.sqrt(35 / decay)))
        if cutoff > 100000:
            raise ValueError('Tiempo demasiado pequeño para la referencia de Fourier.')
        k = np.arange(1, cutoff+1, dtype=float)
        coeff = 2 * (np.sin(np.pi*k*hi)-np.sin(np.pi*k*lo))/(np.pi*k)
        axes.append(width/L + (coeff*np.exp(-decay*k*k)) @ np.cos(np.pi*k[:,None]*x))
    x,y,z = axes
    ambient = initial['ambient_temperature']
    return ambient + (initial['hot_temperature']-ambient)*x[:,None,None]*y[None,:,None]*z[None,None,:]


def _orders(rows, key='dx'):
    return [float(math.log(a['rmse']/b['rmse'])/math.log(a[key]/b[key]))
            if a['rmse'] > 0 and b['rmse'] > 0 and a[key] != b[key] else None
            for a,b in zip(rows, rows[1:])]


def run_convergence_study(configs: Sequence[dict[str, Any]],
                          simulator_factory: Callable[..., Any] | None = None,
                          times: Sequence[float] | None = None) -> dict[str, Any]:
    """Refina dx y dt con el mismo cubo caliente físico, sin obstáculos.

    La fábrica opcional recibe una configuración, como HeatSimulator.from_config.
    Por defecto se compara en el menor max_time común. Los tiempos deben ser
    múltiplos de todos los dt. Se exige que la caja esté alineada y centrada
    exactamente en cada malla para no confundir error geométrico con numérico.
    Devuelve filas por resolución/tiempo y órdenes entre pares de mallas.
    """
    from simulation import HeatSimulator
    factory = simulator_factory or HeatSimulator.from_config
    configs = list(configs)
    if len(configs) < 2:
        raise ValueError('Se necesitan al menos dos resoluciones.')
    for cfg in configs:
        result = validate_config(cfg)
        if not result['valid']:
            raise ValueError('; '.join(result['errors']))
    first = configs[0]
    L = tuple(first['domain']['domain_size']); D = first['physics']['diffusivity']
    initial = first['initial_conditions']
    horizon = min(c['simulation']['max_time'] for c in configs)
    ts = np.asarray([horizon] if times is None else times, dtype=float)
    if ts.ndim != 1 or ts.size == 0 or not np.isfinite(ts).all() or np.any(ts < 0) or np.any(ts > horizon + 1e-12) or np.any(np.diff(ts) <= 0) or ts[-1] <= 0:
        raise ValueError('Tiempos crecientes, comunes al horizonte y con al menos uno positivo.')
    rows = []
    configs.sort(key=lambda c: c['domain']['domain_size'][0]/c['domain']['grid_shape'][0], reverse=True)
    last_dx = math.inf
    for cfg in configs:
        if tuple(cfg['domain']['domain_size']) != L or cfg['physics']['diffusivity'] != D or cfg['initial_conditions'] != initial or cfg['obstacles']['density'] != 0:
            raise ValueError('La convergencia requiere el mismo problema físico sin obstáculos.')
        shape = tuple(int(n) for n in cfg['domain']['grid_shape']); dx = L[0]/shape[0]; dt = cfg['simulation']['dt']
        if dx >= last_dx:
            raise ValueError('Las resoluciones deben tener pasos espaciales distintos.')
        last_dx = dx
        for n, width in zip(shape, initial['hot_region_size']):
            count = round(width/dx)
            if count < 1 or not math.isclose(width/dx, count, abs_tol=1e-9) or (n-count)%2:
                raise ValueError('La región caliente debe estar exactamente centrada y alineada en todas las mallas.')
        steps = np.rint(ts/dt).astype(int)
        if not np.allclose(steps*dt, ts, rtol=1e-10, atol=1e-12):
            raise ValueError('Los tiempos deben ser múltiplos de cada dt.')
        sim = factory(cfg); previous = 0
        if sim.get_obstacles().any():
            raise ValueError('La solución analítica requiere ausencia de obstáculos.')
        for t, step in zip(ts, steps):
            sim.step(int(step-previous)); previous = step
            actual = sim.get_temperature()
            reference = _box_reference(shape, L, D, float(t), initial)
            rows.append(dict(run_id=cfg['run_id'], grid_shape=list(shape), dx=dx, dt=dt,
                             r=D*dt/dx**2, time_s=float(t), steps=int(step),
                             rmse=calculate_rmse(actual, reference)))
    orders = [{'time_s':float(t), 'orders':_orders([r for r in rows if r['time_s']==t])} for t in ts if t>0]
    return {'reference':'continuous_neumann_hot_box_fourier', 'times_s':ts.tolist(),
            'resolutions':rows, 'orders':orders, 'observed_orders':orders[-1]['orders']}


def smooth_mode_study(configs, time=0.01):
    """Ensayo adicional con modo coseno suave (sin discontinuidad inicial)."""
    from simulation import HeatSimulator
    rows=[]
    for cfg in configs:
        shape=tuple(cfg['domain']['grid_shape']); L=cfg['domain']['domain_size']; D=cfg['physics']['diffusivity']; dt=cfg['simulation']['dt']; dx=L[0]/shape[0]
        steps=round(time/dt)
        if not math.isclose(steps*dt,time,abs_tol=1e-12):
            raise ValueError('Tiempo no alineado.')
        T0=analytical_solution(shape,L,D,[0],[(1,1,1)],[30],50)[0]
        exact=analytical_solution(shape,L,D,[time],[(1,1,1)],[30],50)[0]
        sim=HeatSimulator(T0,np.zeros(shape,bool),dx,dt,D); sim.step(steps)
        rows.append(dict(grid_shape=list(shape),dx=dx,dt=dt,time_s=time,rmse=calculate_rmse(sim.get_temperature(),exact)))
    return {'resolutions':rows,'observed_orders':_orders(rows)}
