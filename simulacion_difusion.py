import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

N = 25
DX = 0.001
DT = 0.001
D = 401 / (8960 * 385)
r = D * DT / DX**2

if r > 1 / 6:
    raise ValueError("El paso de tiempo es demasiado grande")

temperatura = np.full((N, N, N), 20.0)
centro = N // 2
temperatura[centro-2:centro+3, centro-2:centro+3, centro-2:centro+3] = 80.0


def actualizar(T):
    P = np.pad(T, 1, mode="edge")
    vecinos = (
        P[2:, 1:-1, 1:-1] + P[:-2, 1:-1, 1:-1]
        + P[1:-1, 2:, 1:-1] + P[1:-1, :-2, 1:-1]
        + P[1:-1, 1:-1, 2:] + P[1:-1, 1:-1, :-2]
    )
    return T + r * (vecinos - 6 * T)


inicial = temperatura.copy()
suma_inicial = temperatura.sum()
media_inicial = temperatura.mean()
registros = [(0, temperatura.min(), temperatura.max(), temperatura.mean())]
fotogramas = [(0, temperatura.copy())]
maximas = [temperatura.max()]
minimas = [temperatura.min()]

for paso in range(1, 1001):
    temperatura = actualizar(temperatura)
    maximas.append(temperatura.max())
    minimas.append(temperatura.min())

    if paso % 10 == 0:
        fotogramas.append((paso, temperatura.copy()))

    if paso in (100, 200, 300):
        registros.append((paso, temperatura.min(), temperatura.max(), temperatura.mean()))

    if temperatura.max() - temperatura.min() < 0.5:
        break

if fotogramas[-1][0] != paso:
    fotogramas.append((paso, temperatura.copy()))

registros.append((paso, temperatura.min(), temperatura.max(), temperatura.mean()))

assert np.isclose(temperatura.sum(), suma_inicial)
assert temperatura.min() >= inicial.min()
assert temperatura.max() <= inicial.max()

print("Paso   Tiempo (s)   Mínima (°C)   Máxima (°C)   Media (°C)")
for numero, minima, maxima, media in registros:
    print(f"{numero:4d}   {numero * DT:10.3f}   {minima:11.3f}   {maxima:11.3f}   {media:10.3f}")

print(f"\nValor de r: {r:.6f} (límite: {1/6:.6f})")
print(f"Diferencia entre sumas inicial y final: {abs(temperatura.sum() - suma_inicial):.10f}")
print(f"Temperatura media inicial: {media_inicial:.3f} °C")
print(f"Temperatura media final:   {temperatura.mean():.3f} °C")
print(f"Tiempo hasta una diferencia menor a 0.5 °C: {paso * DT:.3f} s")

fig = plt.figure(figsize=(6, 5))
ax = fig.add_subplot(111, projection="3d")
x, y, z = np.where(inicial > 20)
ax.scatter(x, y, z, color="orangered", s=20, alpha=0.7)
ax.set(xlim=(0, N - 1), ylim=(0, N - 1), zlim=(0, N - 1))
ax.set_xlabel("Celda x")
ax.set_ylabel("Celda y")
ax.set_zlabel("Celda z")
ax.set_title("Malla 3D: región central a 80 °C")
fig.tight_layout()
fig.savefig("cuadricula_3d.png", dpi=160)
plt.close(fig)

momentos = [fotogramas[0], fotogramas[10], fotogramas[20], fotogramas[-1]]
fig, ejes = plt.subplots(2, 2, figsize=(9, 7))
for ax, (numero, T) in zip(ejes.flat, momentos):
    imagen = ax.imshow(T[:, :, centro], origin="lower", cmap="inferno")
    fig.colorbar(imagen, ax=ax, label="°C")
    ax.set_title(f"t = {numero * DT:.3f} s")
    ax.set_xlabel("Celda x")
    ax.set_ylabel("Celda y")
fig.suptitle("Difusión de calor: sección central del cubo")
fig.tight_layout()
fig.savefig("temperaturas.png", dpi=160)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4.5))
tiempos = np.arange(len(maximas)) * DT
ax.plot(tiempos, maximas, label="Temperatura máxima")
ax.plot(tiempos, minimas, label="Temperatura mínima")
ax.axhline(media_inicial, linestyle="--", color="gray", label="Temperatura media")
ax.set_xlabel("Tiempo (s)")
ax.set_ylabel("Temperatura (°C)")
ax.set_title("Evolución de las temperaturas")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig("evolucion.png", dpi=160)
plt.close(fig)

fig, ax = plt.subplots(figsize=(6.5, 5.5))
imagen = ax.imshow(inicial[:, :, centro], origin="lower", cmap="inferno")
fig.colorbar(imagen, ax=ax, label="Temperatura (°C)")
ax.set_xlabel("Celda x")
ax.set_ylabel("Celda y")


def mostrar(indice):
    numero, T = fotogramas[indice]
    imagen.set_data(T[:, :, centro])
    imagen.set_clim(T.min(), T.max())
    ax.set_title(f"Sección central — t = {numero * DT:.3f} s")
    return (imagen,)


animacion = FuncAnimation(fig, mostrar, frames=len(fotogramas), interval=100,
                          repeat=False, cache_frame_data=False)
animacion.save("animacion.gif", writer="pillow", fps=10)
plt.show()
