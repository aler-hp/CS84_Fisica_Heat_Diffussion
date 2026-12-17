# Informe de preparacion experimental (I4 V0.4)

- **Decision global**: **NOT_READY**
- **Modo**: `official`
- **Generado**: `2026-12-17T00:05:15.489250+00:00`
- **Version de codigo**: `bf2dc710c70f` (dirty=True)

## Resumen

| Estado | Cantidad |
|---|---:|
| PASS | 30 |
| WARNING | 3 |
| FAIL | 6 |
| NOT_CHECKED | 3 |
| **Total** | **42** |

## Dependencias

- Origenes: `{'simulation': 'real', 'metrics': 'real', 'validation': 'real'}`
- `uses_provisional`: `False`
- `all_real`: `True`
- Componentes: `{'simulation': 'simulation.simulator.HeatSimulator', 'metrics': 'metrics.tracker.MetricsTracker', 'validation': 'validation.verification.validate_config'}`

## Bloqueos

- `dep.i2.analytical_solution` (FAIL): I2: solucion analitica de modos coseno disponible y funcional — NotImplementedError: analytical_solution aun no esta implementado: responsabilidad de I2.
- `dep.i2.calculate_rmse` (FAIL): I2: calculate_rmse funcional sobre celdas libres — NotImplementedError: calculate_rmse aun no esta implementado: responsabilidad de I2.
- `dep.i2.check_energy_conservation` (FAIL): I2: conservacion de energia disponible y funcional — NotImplementedError: check_energy_conservation aun no esta implementado: responsabilidad de I2.
- `dep.i2.check_temperature_bounds` (FAIL): I2: limites termicos disponibles y funcionales — NotImplementedError: check_temperature_bounds aun no esta implementado: responsabilidad de I2.
- `dep.i2.check_obstacle_insulation` (FAIL): I2: aislamiento de obstaculos disponible y funcional — NotImplementedError: check_obstacle_insulation aun no esta implementado: responsabilidad de I2.
- `dep.i2.run_convergence_study` (FAIL): I2: estudio de convergencia disponible y funcional — NotImplementedError: run_convergence_study aun no esta implementado: responsabilidad de I2.
- `results.energy_conservation` (NOT_CHECKED): Conservacion de energia en celdas libres dentro de tolerancia de I2 — No verificable: validation.check_energy_conservation no implementado (check_energy_conservation aun no esta implementado: responsabilidad de I2.).
- `results.temperature_bounds` (NOT_CHECKED): Temperaturas dentro de limites fisicos iniciales — No verificable: validation.check_temperature_bounds no implementado (check_temperature_bounds aun no esta implementado: responsabilidad de I2.).
- `results.obstacle_insulation` (NOT_CHECKED): Ausencia de transferencia termica a traves de obstaculos impermeables — No verificable: validation.check_obstacle_insulation no implementado (check_obstacle_insulation aun no esta implementado: responsabilidad de I2.).

## Comprobaciones

| ID | Categoria | Descripcion | Estado | Critica | Responsable | Evidencia |
|---|---|---|---|---|---|---|
| `dep.no_mocks` | dependencias_cientificas | Ausencia de mocks en ejecucion oficial | **PASS** | si | I4 | origins={'simulation': 'real', 'metrics': 'real', 'validation': 'real'}; uses_provisional=False; all_real=True. |
| `dep.i1.simulator` | dependencias_cientificas | I1: simulador y actualizacion funcionales (sin obstaculos y con obstaculos) | **PASS** | si | I1 | central_hot_region coincide con fixture reference_field; update_temperature conserva celda bloqueada; HeatSimulator.step avanza tiempo y mantiene valores finitos. |
| `dep.i1.obstacles` | dependencias_cientificas | I1: generadores de obstaculos reproducibles y proteccion de region | **PASS** | si | I1 | random/grouped reproducen con semilla 42; ordered es determinista e ignora semilla; protected_region permanece libre. |
| `dep.i2.validate_config` | dependencias_cientificas | I2: validate_config acepta validas y rechaza inestables/no cubicas | **PASS** | si | I2 | input_example y stable validos; unstable (r=0.2325>1/6) y celdas no cubicas rechazados sin excepciones. |
| `dep.i2.analytical_solution` | dependencias_cientificas | I2: solucion analitica de modos coseno disponible y funcional | **FAIL** | si | I2 | NotImplementedError: analytical_solution aun no esta implementado: responsabilidad de I2. |
| `dep.i2.calculate_rmse` | dependencias_cientificas | I2: calculate_rmse funcional sobre celdas libres | **FAIL** | si | I2 | NotImplementedError: calculate_rmse aun no esta implementado: responsabilidad de I2. |
| `dep.i2.check_energy_conservation` | dependencias_cientificas | I2: conservacion de energia disponible y funcional | **FAIL** | si | I2 | NotImplementedError: check_energy_conservation aun no esta implementado: responsabilidad de I2. |
| `dep.i2.check_temperature_bounds` | dependencias_cientificas | I2: limites termicos disponibles y funcionales | **FAIL** | si | I2 | NotImplementedError: check_temperature_bounds aun no esta implementado: responsabilidad de I2. |
| `dep.i2.check_obstacle_insulation` | dependencias_cientificas | I2: aislamiento de obstaculos disponible y funcional | **FAIL** | si | I2 | NotImplementedError: check_obstacle_insulation aun no esta implementado: responsabilidad de I2. |
| `dep.i2.run_convergence_study` | dependencias_cientificas | I2: estudio de convergencia disponible y funcional | **FAIL** | si | I2 | NotImplementedError: run_convergence_study aun no esta implementado: responsabilidad de I2. |
| `dep.i3.metrics` | dependencias_cientificas | I3: metricas espaciales, temporal, homogenizacion y difusividad efectiva verificadas | **PASS** | si | I3 | Valores de fixtures verificados (uniforme 20/0/0; dos niveles 40/800/10000; obstaculos 39.2/783.36/10000; t_hom=3.0; D_eff=2e-4, R2=1; ventana null -> None). |
| `dep.i5.analysis` | dependencias_cientificas | I5: carga de resultados, estadisticas y tablas compatibles | **PASS** | si | I5 | load_results(fixtures): summary 45 filas; calculate_statistics y generate_comparison_tables funcionales. |
| `plan.expansion_45` | configuracion_experimental | Plan oficial expande exactamente 45 configuraciones y 13 escenarios | **PASS** | si | I4 | configuraciones=45; escenarios=13; conteos={'none': 1, 'random': 20, 'ordered': 4, 'grouped': 20}. |
| `plan.ids_seeds` | configuracion_experimental | Identificadores unicos, expansion reproducible y semillas 42-46 | **PASS** | si | I4 | run_id unicos=45/45; expansion repetible=True; semillas estocasticas=True; ordered determinista=True. |
| `plan.physical_consistency` | configuracion_experimental | Parametros fisicos, condiciones iniciales y frontera adiabatica consistentes | **PASS** | si | I4/I2 | secciones comunes iguales en 45 configuraciones=True; adiabatic=True; central_hot_region 20/80 C=True. |
| `plan.stability` | configuracion_experimental | Cumplimiento de estabilidad numerica r = D*dt/dx^2 <= 1/6 via I2 | **PASS** | si | I2/I4 | valid_config en 45/45=True; r=[0.11625]; invalidas={}. |
| `plan.geometry_coherent` | configuracion_experimental | Coherencia domain_size / grid_shape / dx con celdas cubicas | **PASS** | si | I4/I2 | geometrias unicas=[((25, 25, 25), (0.025, 0.025, 0.025), 0.001)]; coherente=True. |
| `plan.evaluation_methodology` | configuracion_experimental | Umbrales, horizonte, intervalos y metodologia de metricas coherentes con el contrato | **PASS** | si | I3/I4 | max_time=2.0; dt=0.001; homogenization_threshold=0.01; metric_interval=1; snapshot_interval=50; fit_window=None. |
| `plan.fit_window` | configuracion_experimental | Ventana de ajuste de difusividad efectiva definida o explicitamente null | **WARNING** | no | I3/I4 | effective_diffusivity_fit_window es null en el plan oficial: no se estima D_eff (permitido por metrics_spec; no invalida la ejecucion). |
| `plan.design_density_distribution` | configuracion_experimental | Densidades y distribuciones de obstaculos acordes al plan experimental | **PASS** | si | I4 | conteos por distribucion={'none': 1, 'random': 20, 'ordered': 4, 'grouped': 20}; densidades=[0.05, 0.1, 0.2, 0.3]. |
| `geom.field_mask` | geometria_inicializacion | Correspondencia campo/mascara y proteccion de la region caliente inicial | **PASS** | si | I1/I4 | formas/tipo coherentes en 45 configuraciones=True; region caliente protegida y conteo esperado=True. |
| `geom.density_target` | geometria_inicializacion | Densidad real de obstaculos coincide con el objetivo contractual | **PASS** | si | I1/I4 | Todas las mascaras cumplen objetivo exacto (round(density*N) acotado por celdas protegidas). random_05_seed42: actual=0.049984 solicitada=0.050; random_05_seed43: actual=0.049984 solicitada=0.050; random_05_seed44: actual=0.049984 solicitada=0.050; random_05_seed45: actual=0.049984 solicitada=0.050 ... |
| `geom.reproducibility` | geometria_inicializacion | Reproducibilidad de mascaras con la misma semilla y determinismo de ordered | **PASS** | si | I1/I4 | mascaras regeneradas identicas para configuraciones verificadas=True. |
| `geom.initial_energy` | geometria_inicializacion | Energia termica inicial consistente entre escenarios comparables | **PASS** | si | I1/I4 | exceso termico inicial sobre celdas libres (sum(T_libre-T_amb)) valores unicos=[7500.0]. |
| `geom.connectivity` | geometria_inicializacion | Identificacion de regiones libres desconectadas y politica experimental | **WARNING** | no | I1/I4 | 29 configuraciones presentan >1 componente libre (ej.: {'grouped_05_seed43': 4, 'grouped_05_seed44': 2, 'grouped_05_seed45': 3, 'grouped_05_seed46': 3, 'grouped_10_seed42': 6}); los contratos no definen una politica de aceptacion/rechazo para regiones desconectadas, por lo que no se descartan automaticamente. |
| `dep.interfaces_smoke` | resultados_numericos | Compatibilidad efectiva I1-I3-I4 mediante ejecucion real de humo | **PASS** | si | I4 | run_experiment(5x6x7, max_time=0.003): status=completed; pasos=3; registros=3; snapshots=3; origenes={'simulation': 'real', 'metrics': 'real', 'validation': 'real'}. |
| `results.finite` | resultados_numericos | Ausencia de NaN o infinitos en celdas libres y series temporales | **PASS** | si | I1/I3/I4 | snapshots finitos en celdas libres=True; registros temporales=3. |
| `results.energy_conservation` | resultados_numericos | Conservacion de energia en celdas libres dentro de tolerancia de I2 | **NOT_CHECKED** | si | I2 | No verificable: validation.check_energy_conservation no implementado (check_energy_conservation aun no esta implementado: responsabilidad de I2.). |
| `results.temperature_bounds` | resultados_numericos | Temperaturas dentro de limites fisicos iniciales | **NOT_CHECKED** | si | I2 | No verificable: validation.check_temperature_bounds no implementado (check_temperature_bounds aun no esta implementado: responsabilidad de I2.). |
| `results.obstacle_insulation` | resultados_numericos | Ausencia de transferencia termica a traves de obstaculos impermeables | **NOT_CHECKED** | si | I2 | No verificable: validation.check_obstacle_insulation no implementado (check_obstacle_insulation aun no esta implementado: responsabilidad de I2.). |
| `results.variance_gradient_nonnegative` | resultados_numericos | Varianza y magnitud del gradiente termico no negativas | **PASS** | si | I3 | min_varianza=37.9351; min_gradiente=2146.1. |
| `results.homogenization` | resultados_numericos | Consistencia del tiempo de homogenizacion con el umbral y trato de no homogenizadas | **PASS** | si | I3/I4 | umbral=0.01; I3 homogenization_time=None; summary homogenized=False, homogenization_time=None; trato no homogenizada preservado=True. |
| `results.effective_diffusivity` | resultados_numericos | Validez del intervalo de ajuste y calculo de difusividad efectiva segun I3 | **PASS** | si | I3/I4 | fit_window=None; I3 effective_diffusivity=None; summary=None. |
| `results.stochastic_reproducibility` | resultados_numericos | Reproducibilidad de una configuracion estocastica (misma semilla) | **PASS** | si | I1/I3/I4 | dos ejecuciones independientes con seed=42 producen summary/timeseries/snapshots identicos=True. |
| `files.export_roundtrip` | integridad_archivos | Exportacion/reimportacion en memoria, NPZ comprimido y contrato de archivos | **PASS** | si | I4/I5 | exportados ['summary.csv', 'timeseries.csv', 'configurations.json', 'metadata.json'] + snapshots/preflight_smoke.npz; np.load recupera arreglos identicos; I5 load_results devuelve summary(1) y timeseries(3); metadata provenance={'simulation': 'real', 'metrics': 'real', 'validation': 'real'}. |
| `files.initial_final_intervals_smoke` | integridad_archivos | Registro de estados inicial y final e intervalos en ejecucion de humo | **PASS** | si | I4 | iterations=[0, 2, 3]; snapshot_iterations=[0, 2, 3]; max_steps=3; metric_interval=2; snapshot_interval=2. |
| `files.time_ordering_intervals` | integridad_archivos | Tiempos e iteraciones ordenados, estados inicial/final e intervalos de registro | **PASS** | si | I4/I5 | metric_interval y dt coherentes con iteraciones/tiempos; baseline: n=2001, it=[0..2000], t_final=2 |
| `files.snapshots_correspondence` | integridad_archivos | Correspondencia e integridad de snapshots NPZ con configuracion y ejecucion | **PASS** | si | I4 | 7 snapshots verificados; baseline: snapshots=41 shape=(25, 25, 25) |
| `files.columns_units_i5` | integridad_archivos | Columnas, unidades y tipos compatibles con I5; procedencia registrada | **PASS** | si | I4/I5 | summary (7, 22), timeseries (14007, 9), configuraciones=7; I5 load_results OK; units=21; metadata origins={'simulation': 'real', 'metrics': 'real', 'validation': 'real'}; uses_provisional=False. |
| `files.baseline_reference` | integridad_archivos | Comparacion del caso base con reference_field de la segunda entrega | **PASS** | si | I1/I2/I3/I4 | inicial exportado mean/var/grad=(20.48, 28.5696, 200); referencia=(20.48, 28.5696, 200); coincide=True. Diferencias de registro/finalizacion justificadas: el flujo oficial ejecuta horizonte completo max_time=2 s con stop_on_homogenization=false y registra cada paso/snapshot cada 50, mientras que la segunda entrega detenia por rango<0.5 C y no registraba todas las iteraciones. |
| `files.storage_output` | integridad_archivos | Espacio de almacenamiento suficiente y directorio de salida accesible | **PASS** | si | I4 | output_dir=C:\Users\Alexander\Desktop\Code\Fisica\heat_difussion_modular\results\official; ancestro=C:\Users\Alexander\Desktop\Code\Fisica\heat_difussion_modular\results; accesible=True; libre=63261.7 MiB; requerido_estimado=529.9 MiB. |
| `files.code_version` | integridad_archivos | Identificacion de la version del codigo utilizado | **WARNING** | no | I4 | commit=bf2dc710c70f2e87e4be6328c1ef041942037dfe; dirty=True; archivos_cambiados=20. |

