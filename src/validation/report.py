"""Ejecuta y exporta la evidencia reproducible del integrante I2.

Desde la raíz: python -m validation.report (tras instalar el proyecto).
No ejecuta las 45 simulaciones de I3/I4.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from .verification import validate_config
from .convergence import run_convergence_study, smooth_mode_study
from .scenarios import physical_study, isolation_study, temporal_study
from simulation import HeatSimulator


def generate_report(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]
    out=root/'results'/'validation'; out.mkdir(parents=True,exist_ok=True)
    bundle=json.loads((root/'configs'/'validation.json').read_text(encoding='utf-8'))['configs']
    stable=bundle['stable']; unstable=bundle['unstable']; configs=bundle['convergence']
    configuration={key:validate_config(cfg) for key,cfg in [('stable',stable),('unstable',unstable),*((c['run_id'],c) for c in configs)]}
    try:
        HeatSimulator.from_config(unstable)
    except ValueError:
        rejection=True
    else:
        rejection=False
    physical=pd.DataFrame(physical_study(stable)); isolation=pd.DataFrame(isolation_study())
    convergence=run_convergence_study(configs,times=[.005,.01])
    smooth=smooth_mode_study(configs); temporal=temporal_study(stable)
    frames={'physical_timeseries':physical,'isolation':isolation,
            'convergence':pd.DataFrame(convergence['resolutions']),
            'smooth_convergence':pd.DataFrame(smooth['resolutions']),
            'temporal_convergence':pd.DataFrame(temporal['resolutions'])}
    summary=physical.groupby('distribution',sort=False).agg(blocked_cells=('blocked_cells','first'),
          max_energy_error=('energy_absolute_error','max'),max_relative_error=('energy_relative_error','max'),
          minimum=('minimum','min'),maximum=('maximum','max'),max_blocked_change=('max_blocked_change','max'),
          passed=('passed','all')).reset_index()
    frames['physical_summary']=summary
    for name,frame in frames.items(): frame.to_csv(out/f'{name}.csv',index=False)
    result={'origin':'real','simulator':'simulation.HeatSimulator','configuration':configuration,
            'unstable_rejected_by_simulator':rejection,'parameters':{'D_m2_s':stable['physics']['diffusivity'],
            'domain_m':stable['domain']['domain_size'],'physical_time_s':stable['simulation']['max_time'],
            'obstacle_density_requested':.2,'seed_random_grouped':42,'temperature_unit':'degC',
            'energy_measure':'sum of free cell temperatures; proportional to thermal energy at fixed rho, cp and cell volume'},
            'physical_summary':summary.to_dict('records'),'isolation':isolation.to_dict('records'),
            'convergence':convergence,'smooth_convergence':smooth,'temporal_convergence':temporal}
    result['passed']=bool(configuration['stable']['valid'] and not configuration['unstable']['valid'] and rejection
        and physical['passed'].all() and isolation['passed'].all()
        and all(1.7<p<2.3 for row in convergence['orders'] for p in row['orders'])
        and all(1.8<p<2.2 for p in smooth['observed_orders'])
        and all(.95<p<1.1 for p in temporal['observed_orders']))
    (out/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':130})
    def save(fig,name):
        fig.tight_layout(); fig.savefig(out/f'{name}.png',dpi=180,bbox_inches='tight'); plt.close(fig)
    labels={'none':'Sin obstáculos','random':'Aleatoria','ordered':'Ordenada','grouped':'Agrupada'}
    fig,ax=plt.subplots(figsize=(7.5,4.2))
    for key,g in physical.groupby('distribution',sort=False):
        ax.plot(g.time_s,g.energy_relative_error,marker='.',markersize=2,label=labels[key])
    ax.set(xlabel='Tiempo (s)',ylabel='Error relativo de la suma térmica',title='Conservación de energía en celdas libres');ax.legend();ax.grid(alpha=.25);save(fig,'energy_conservation')
    fig,ax=plt.subplots(figsize=(7.5,4.2))
    for key,g in physical.groupby('distribution',sort=False):
        ax.plot(g.time_s,g.maximum,label=labels[key]); ax.plot(g.time_s,g.minimum,linestyle=':',color=ax.lines[-1].get_color())
    ax.axhline(80,color='gray',linewidth=.8);ax.axhline(20,color='gray',linewidth=.8)
    ax.set(xlabel='Tiempo (s)',ylabel='Temperatura (°C)',title='Principio del máximo: extremos térmicos');ax.legend();ax.grid(alpha=.25);save(fig,'temperature_bounds')
    fig,ax=plt.subplots(figsize=(7.5,4.2))
    for time,g in frames['convergence'].groupby('time_s'):
        ax.loglog(g.dx,g.rmse,'o-',label=f'Caja caliente, t={time:g} s')
    g=frames['smooth_convergence'];ax.loglog(g.dx,g.rmse,'s-',label='Modo coseno, t=0.01 s')
    h=g.dx.to_numpy();ax.loglog(h,g.rmse.iloc[0]*(h/h[0])**2,'--',label='Referencia pendiente 2')
    ax.set(xlabel='Paso espacial (m)',ylabel='RMSE (°C)',title='Convergencia conjunta: Δt proporcional a Δx²');ax.grid(True,which='both',alpha=.25);ax.legend();save(fig,'spatial_convergence')
    fig,ax=plt.subplots(figsize=(7.5,4.2));g=frames['temporal_convergence'];ax.loglog(g.dt,g.rmse,'o-',label='Error frente a solución semidiscreta');ax.loglog(g.dt,g.rmse.iloc[0]*g.dt/g.dt.iloc[0],'--',label='Referencia pendiente 1');ax.set(xlabel='Paso temporal (s)',ylabel='RMSE (°C)',title='Convergencia temporal a malla fija');ax.grid(True,which='both',alpha=.25);ax.legend();save(fig,'temporal_convergence')
    fig,ax=plt.subplots(figsize=(7.5,4.2)); ax.bar(isolation.axis,isolation.control_without_barrier_change,label='Sin barrera (control)');ax.scatter(isolation.axis,isolation.max_free_change,marker='x',s=75,label='Con barrera');ax.set(xlabel='Eje perpendicular a la barrera',ylabel='Cambio máximo en celdas libres (°C)',title='Aislamiento: barrera completa frente al control');ax.legend();save(fig,'obstacle_insulation')
    # Corte de una ejecución real comparado con la solución analítica de caja.
    from .convergence import _box_reference
    sim=HeatSimulator.from_config(configs[0]);sim.step(10);T=sim.get_temperature();L=configs[0]['domain']['domain_size'];ref=_box_reference(T.shape,L,stable['physics']['diffusivity'],sim.get_time(),configs[0]['initial_conditions']);mid=T.shape[2]//2
    fig,ax=plt.subplots(1,3,figsize=(11,3.6),layout='constrained'); extent=[0,L[1]*1000,0,L[0]*1000];vmin=min(T[:,:,mid].min(),ref[:,:,mid].min());vmax=max(T[:,:,mid].max(),ref[:,:,mid].max());
    for a,data,title in zip(ax[:2],[T[:,:,mid],ref[:,:,mid]],['Simulador I1','Solución continua']):
        im=a.imshow(data,origin='lower',extent=extent,vmin=vmin,vmax=vmax,cmap='inferno');a.set_title(title);a.set(xlabel='y (mm)',ylabel='x (mm)')
    fig.colorbar(im,ax=ax[:2],shrink=.75,label='°C');err=T[:,:,mid]-ref[:,:,mid];lim=np.max(np.abs(err));im=ax[2].imshow(err,origin='lower',extent=extent,vmin=-lim,vmax=lim,cmap='coolwarm');ax[2].set(title='Error firmado',xlabel='y (mm)',ylabel='x (mm)');fig.colorbar(im,ax=ax[2],shrink=.75,label='°C');fig.savefig(out/'analytical_comparison.png',dpi=180);plt.close(fig)
    return result


if __name__=='__main__':
    result=generate_report()
    print('Validación global:', 'APROBADA' if result['passed'] else 'FALLÓ')
    print('Órdenes caja:',result['convergence']['orders'])
    print('Órdenes modo suave:',result['smooth_convergence']['observed_orders'])
    print('Órdenes temporales:',result['temporal_convergence']['observed_orders'])
    raise SystemExit(0 if result['passed'] else 1)
