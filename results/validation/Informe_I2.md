# Validación matemática y numérica del simulador de difusión térmica 3D

## Metodología

La validación se realizó sobre `HeatSimulator`, implementado por I1, sin sustituir su algoritmo. Se consideró un cubo de cobre de 0,025 m por lado, difusividad D = 1,1625 × 10⁻⁴ m²/s, temperaturas iniciales de 20 y 80 °C y fronteras externas adiabáticas. Los ensayos de validación son distintos de las 45 ejecuciones del diseño experimental. Todos los datos de esta sección proceden de ejecuciones reales del simulador; no se utilizaron mocks ni resultados sintéticos como evidencia.

### Estabilidad y conservación

La ecuación de difusión es ∂T/∂t = D ∇²T. La actualización explícita en una celda libre i es Tᵢⁿ⁺¹ = (1 − qᵢr)Tᵢⁿ + r Σⱼ Tⱼⁿ, donde qᵢ es el número de vecinos libres (como máximo seis) y r = D Δt/Δx². Para r entre cero y 1/6, los pesos son no negativos y suman uno. Por tanto, el nuevo valor no puede salir de los extremos iniciales. Además, el flujo discreto de i hacia j tiene igual magnitud y signo contrario al flujo de j hacia i; al sumar sobre las celdas libres, los términos internos se cancelan. Las fronteras adiabáticas no aportan flujo externo.

La suma S = Σᵢ Tᵢ sobre celdas libres es proporcional a la energía térmica respecto a una referencia fija si la densidad, el calor específico y el volumen de las celdas permanecen constantes: E = ρ cₚ Δx³ Σᵢ (Tᵢ − Tref). No se calculó E en joules porque el modelo no requiere ρ ni cₚ por separado. La comparación se realiza dentro de una misma malla y máscara, no entre mallas distintas.

Para el caso base, Δx = 0,001 m y Δt = 0,001 s, lo que da r = 0,11625. El máximo paso estable teórico es Δt = Δx²/(6D) ≈ 0,00143369 s. Al utilizar Δt = 0,002 s se obtiene r = 0,2325, por encima de 1/6; tanto el validador como el constructor del simulador rechazaron esta configuración.

### Solución analítica y error

Se emplearon modos de coseno que satisfacen las condiciones de Neumann homogéneas. Para un modo m = (mₓ,mᵧ,m_z), la solución continua es T = Tₐ + c exp[−Dπ²t Σⱼ(mⱼ/Lⱼ)²] Πⱼ cos(πmⱼxⱼ/Lⱼ). La derivada normal se anula en ambos extremos de cada eje. La solución de caja caliente se obtiene por superposición de estos modos: para una ventana [a,b] en coordenadas normalizadas, el coeficiente constante es b−a y el coeficiente del modo k≥1 es 2[sin(kπb)−sin(kπa)]/(kπ). Se multiplica la expansión de los tres ejes y se escala por el contraste térmico inicial de 60 °C. Los modos se evalúan en centros de celda y se truncan cuando la envolvente exponencial decae por debajo de exp(−35). La caja de 5 mm está exactamente representada y centrada en las tres mallas utilizadas.

El error se cuantificó como RMSE = √[(1/N) Σᵢ(Tnum,ᵢ − Tref,ᵢ)²]. Se compararon las soluciones a los mismos tiempos físicos de 0,005 y 0,01 s. El orden observado se calculó con p = ln(e_gruesa/e_fina)/ln(h_gruesa/h_fina). El esquema explícito posee error temporal de primer orden y espacial de segundo orden para soluciones suaves; al mantener r constante, Δt es proporcional a Δx² y se espera orden conjunto cercano a dos. Para verificar por separado la integración temporal, se fijó Δx y se comparó con la evolución semidiscreta exacta de un modo propio del laplaciano discreto: λₕ = −4 Σⱼ sin²(πmⱼ/(2nⱼ))/Δx². Esta referencia evita confundir el error temporal con el espacial.

### Aislamiento

Se empleó una barrera completa de una celda de espesor en cada dirección de una malla 5³. Las regiones libres se inicializaron a 80 y 20 °C, y la barrera se probó con valores almacenados de 999 y −999 °C (sin significado físico). Se compararon ambas ejecuciones tras 50 pasos y se incluyó un control sin barrera. Esto comprueba algo más fuerte que la mera invariancia de las celdas bloqueadas: su valor no influye sobre las celdas libres y no hay transferencia entre las regiones separadas. Se verificaron también configuraciones sin obstáculos y con distribuciones aleatoria, ordenada y agrupada, densidad del 20 %, semilla 42 para las estocásticas y protección de la región caliente. Se midió cada estado desde t = 0 hasta t = 0,05 s.

## Resultados

### Conservación y límites térmicos

| Distribución | Celdas bloqueadas | Error absoluto máximo de S | Error relativo máximo | Intervalo global (°C) | Cambio bloqueado máximo (°C) |
|---|---:|---:|---:|---|---:|
| Sin obstáculos | 0 | 5,821 × 10⁻¹¹ | 1,819 × 10⁻¹⁶ | [20, 80] | 0 |
| Aleatoria | 3125 | 2,910 × 10⁻¹¹ | 1,130 × 10⁻¹⁶ | [20, 80] | 0 |
| Ordenada | 3125 | 2,910 × 10⁻¹¹ | 1,130 × 10⁻¹⁶ | [20, 80] | 0 |
| Agrupada | 3125 | 2,910 × 10⁻¹¹ | 1,130 × 10⁻¹⁶ | [20, 80] | 0 |

Los 204 estados comprobados (51 por distribución, incluido el estado inicial) cumplieron los criterios. Los errores de conservación son del orden del redondeo de coma flotante. La región caliente permaneció libre de obstáculos. Las temperaturas libres no salieron del intervalo inicial; esto concuerda con el principio del máximo.

![Conservación de energía](energy_conservation.png)

![Extremos térmicos](temperature_bounds.png)

### Convergencia conjunta

| Malla | Δx (m) | Δt (s) | RMSE a 0,005 s (°C) | RMSE a 0,01 s (°C) |
|---|---:|---:|---:|---:|
| 25³ | 0,001 | 0,001 | 0,10903315 | 0,04599243 |
| 50³ | 0,0005 | 0,00025 | 0,02219554 | 0,01086881 |
| 100³ | 0,00025 | 0,0000625 | 0,00537798 | 0,00268991 |

A 0,01 s, los órdenes observados fueron 2,0812 y 2,0146; el RMSE disminuyó aproximadamente 17,1 veces entre las mallas extrema gruesa y fina. El ensayo de modo coseno suave obtuvo órdenes 2,0026 y 2,0007. A 0,005 s, los órdenes de la caja fueron 2,2964 y 2,0451; la desviación del primer par se relaciona con el régimen temprano y la discontinuidad inicial, por lo que el ensayo suave es una comprobación complementaria más limpia del orden asintótico.

![Comparación analítica](analytical_comparison.png)

![Convergencia conjunta](spatial_convergence.png)

### Convergencia temporal

| Δt (s) | RMSE (°C) frente a referencia semidiscreta |
|---:|---:|
| 0,001 | 0,00152387 |
| 0,0005 | 0,00076056 |
| 0,00025 | 0,00037994 |
| 0,000125 | 0,00018988 |

Los órdenes 1,0026; 1,0013 y 1,0006 confirman el comportamiento de primer orden del método de Euler explícito. Al reducir Δt a la mitad, el error temporal se reduce aproximadamente a la mitad.

![Convergencia temporal](temporal_convergence.png)

### Aislamiento de obstáculos

En los tres ejes, el cambio máximo de las celdas libres y bloqueadas fue exactamente 0 °C; la diferencia entre ejecuciones con distinto valor en los obstáculos fue también 0 °C. En el control sin barrera se registró un cambio máximo de aproximadamente 33,7601 °C. La ausencia de cambio en las regiones aisladas no se debe a que el simulador esté detenido: el control evidencia difusión cuando se permite el intercambio térmico.

![Aislamiento de obstáculos](obstacle_insulation.png)

## Discusión y alcance

La validación respalda la implementación del esquema numérico para el modelo de difusión idealizado, incluyendo las fronteras adiabáticas y los obstáculos perfectamente aislantes. No se ha demostrado concordancia con mediciones experimentales reales ni se garantiza el mismo error en cualquier geometría. La comparación continua se hizo sin obstáculos, para los cuales existe una referencia analítica adecuada; las geometrías con obstáculos se comprobaron mediante conservación, límites e invariancia de regiones aisladas. La convergencia conjunta no separa por sí sola los errores espacial y temporal, razón por la cual se añadió el estudio semidiscreto. La elección del horizonte de 0,05 s, las mallas y las configuraciones estable/inestable procede del archivo de validación del proyecto; el 20 % y la semilla 42 son parámetros controlados adicionales para estos ensayos.

Los resultados permiten continuar con las métricas y el diseño experimental de I3 e I4. Los archivos CSV, JSON y PNG de este directorio contienen la evidencia y `notebooks/validation.ipynb` permite regenerarla. Las pruebas del módulo se ejecutan con `python -m pytest tests/test_validation.py -q` y las gráficas mediante `python -m validation.report` desde la raíz tras instalar el proyecto.
