"""Ensayos dinámicos de I2 sobre HeatSimulator, sin mocks ni otro solver."""
from __future__ import annotations
from copy import deepcopy
import numpy as np
from simulation import HeatSimulator
from .verification import (validate_config, check_energy_conservation,
                           check_temperature_bounds, check_obstacle_insulation)


def physical_study(config):
    """Mide energía, límites y cambios bloqueados a cada paso en cuatro geometrías."""
    rows=[]
    for distribution in ('none','random','ordered','grouped'):
        cfg=deepcopy(config)
        cfg['obstacles'].update(distribution=distribution,density=0 if distribution=='none' else .2,
                                seed=42 if distribution in ('random','grouped') else None)
        result=validate_config(cfg)
        if not result['valid']:
            raise ValueError(result['errors'])
        sim=HeatSimulator.from_config(cfg)
        initial=sim.get_temperature(); mask=sim.get_obstacles()
        lo,hi=initial[~mask].min(),initial[~mask].max()
        protected=not np.any(mask & (initial==cfg['initial_conditions']['hot_temperature']))
        steps=int(round(cfg['simulation']['max_time']/cfg['simulation']['dt']))
        for step in range(steps+1):
            current=sim.get_temperature()
            energy=check_energy_conservation(initial,current,mask)
            bounds=check_temperature_bounds(current,lo,hi,mask)
            insulation=check_obstacle_insulation(initial,current,mask)
            rows.append(dict(distribution=distribution,step=step,time_s=sim.get_time(),
                             blocked_cells=int(mask.sum()),actual_density=float(mask.mean()),
                             protected_hot_region=bool(protected),initial_sum=energy['initial_sum'],
                             final_sum=energy['final_sum'],energy_absolute_error=energy['absolute_error'],
                             energy_relative_error=energy['relative_error'],energy_tolerance=energy['tolerance'],
                             minimum=bounds['minimum'],maximum=bounds['maximum'],
                             max_blocked_change=insulation['max_blocked_change'],
                             passed=energy['passed'] and bounds['passed'] and insulation['passed'] and protected))
            if step<steps: sim.step()
    return rows


def isolation_study(dx=.001,dt=.001,D=.00011625,steps=50):
    """Barrera total en cada eje, sin salto periódico exterior, y contraste bloqueado.

    Dos regiones uniformes a 80 y 20 °C no deben cambiar. Se altera solo el
    valor almacenado en la barrera para comprobar que no influye en las libres.
    También se retira la barrera como control positivo del transporte.
    """
    rows=[]
    for axis in range(3):
        shape=(5,5,5); coords=np.indices(shape)[axis]; mask=coords==2
        initial=np.where(coords<2,80.,20.); initial[mask]=999.
        changed=initial.copy(); changed[mask]=-999.
        sim=HeatSimulator(initial,mask,dx,dt,D)
        twin=HeatSimulator(changed,mask,dx,dt,D)
        control_initial=np.where(coords<2,80.,20.)
        control=HeatSimulator(control_initial,np.zeros(shape,bool),dx,dt,D)
        for _ in range(steps):
            sim.step(); twin.step(); control.step()
        final=sim.get_temperature(); other=twin.get_temperature()
        drift=float(np.max(np.abs(final[~mask]-initial[~mask])))
        influence=float(np.max(np.abs(final[~mask]-other[~mask])))
        control_change=float(np.max(np.abs(control.get_temperature()-control_initial)))
        result=check_obstacle_insulation(initial,final,mask)
        rows.append(dict(axis='xyz'[axis],steps=steps,time_s=sim.get_time(),
                         max_free_change=drift,max_blocked_influence=influence,
                         max_blocked_change=result['max_blocked_change'],
                         control_without_barrier_change=control_change,
                         passed=bool(result['passed'] and drift<=1e-12 and influence<=1e-12 and control_change>1e-6)))
    return rows


def temporal_study(config):
    """Refina solo dt a dx fijo frente al modo exacto semidiscreto.

    El laplaciano discreto tiene autovalor -4 sum(sin(pi*m/(2*n))²)/dx².
    Esto separa error temporal de espacial sin implementar otro simulador.
    """
    from .analytical import analytical_solution, calculate_rmse
    from .convergence import _orders
    shape=tuple(config['domain']['grid_shape']); lengths=config['domain']['domain_size']; dx=lengths[0]/shape[0]
    D=config['physics']['diffusivity']; dt0=config['simulation']['dt']; t=10*dt0
    mode=(1,1,1); T0=analytical_solution(shape,lengths,D,[0],[mode],[30],50)[0]
    lam=-4*sum(np.sin(np.pi*m/(2*n))**2 for m,n in zip(mode,shape))/dx**2
    reference=50+(T0-50)*np.exp(D*lam*t)
    rows=[]
    for div in (1,2,4,8):
        dt=dt0/div; sim=HeatSimulator(T0,np.zeros(shape,bool),dx,dt,D); sim.step(10*div)
        rows.append(dict(dx=dx,dt=dt,time_s=t,rmse=calculate_rmse(sim.get_temperature(),reference)))
    return {'resolutions':rows,'observed_orders':_orders(rows,'dt')}
