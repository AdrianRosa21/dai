# PosturaIA - aplicación Flet con modelo local

Aplicación educativa de Rodrigo Rosa para orientar sobre posibles asimetrías o
problemas posturales visibles de la espalda. Solicita una fotografía posterior y
otra lateral, valida ambas imágenes y ejecuta localmente dos modelos de visión.

La aplicación **no identifica enfermedades ni ofrece diagnósticos médicos**. Los
resultados son experimentales y deben entenderse únicamente como una orientación
para decidir si conviene consultar a un profesional de la salud.

## Qué funciona actualmente

- Flujo completo en Flet: preparación, fotografías, revisión, análisis y resultado.
- Dos opciones para cada vista: subir una imagen o usar la cámara.
- Captura automática manos libres después de una cuenta regresiva de 5 segundos.
- Validación local de formato, resolución, iluminación, contraste y nitidez.
- Detección real de landmarks corporales con MediaPipe Pose.
- Comprobación geométrica para separar una vista lateral de una no lateral.
- Modelo posterior Random Forest con tres características posturales.
- Modelo lateral Random Forest con dos ángulos posturales.
- Una sola respuesta preventiva generada a partir de las dos predicciones.
- Guía visual posterior con los landmarks realmente detectados por MediaPipe.
- Motivos concretos si no se detecta una pose o faltan puntos corporales.
- Procesamiento en memoria y sin llamadas de red.

## Modelos conectados

La integración usa los artefactos recibidos en la carpeta hermana
`Problemas_espalda`:

- `modelo_posterior.pkl`
- `modelo_lateral.pkl`

Los dos archivos recibidos también se copiaron en `model_assets/`, por lo que el
proyecto clonado desde GitHub funciona aunque la carpeta hermana no exista.

El orden para localizar los modelos es:

1. La ruta indicada en `POSTURAIA_MODEL_DIR`.
2. La copia local verificada `model_assets/`.
3. La carpeta hermana `Problemas_espalda`.

Ejemplo para elegir otra carpeta:

```powershell
$env:POSTURAIA_MODEL_DIR="D:\modelos\Problemas_espalda"
```

Las clases originales del dataset se mantienen únicamente dentro del adaptador.
La interfaz convierte cualquier clase no normal en lenguaje general como
“posible asimetría posterior” o “posible patrón postural”, sin mostrarla como una
enfermedad o diagnóstico.

Antes de abrir un `.pkl`, la app comprueba su hash SHA-256 contra los checkpoints
recibidos. Esto evita deserializar por accidente un archivo sustituido o dañado.

## Cómo iniciar

Se requiere **Python 3.12**. El entorno anterior de Python 3.14 no es compatible
con la versión de MediaPipe necesaria para reproducir el extractor del notebook.

La forma más sencilla es hacer doble clic en:

```text
INICIAR_POSTURAIA.bat
```

El lanzador crea `.venv-modelo`, comprueba todas las dependencias y abre la app.

### Instalación manual

Desde PowerShell:

```powershell
cd "C:\ruta\al\proyecto\PosturaIA_Rodrigo"
py -3.12 -m venv .venv-modelo
& .\.venv-modelo\Scripts\python.exe -m pip install -r requirements.txt
```

Puede ejecutarse directamente con Python:

```powershell
& .\.venv-modelo\Scripts\python.exe main.py
```

O mediante la CLI de Flet:

```powershell
& .\.venv-modelo\Scripts\flet.exe run main.py
```

Si activa primero el entorno:

```powershell
& .\.venv-modelo\Scripts\Activate.ps1
python main.py
flet run main.py
```

## Cómo tomar las fotografías

### Vista posterior

- Espalda recta y centrada frente a la cámara.
- Hombros, cintura y caderas completamente visibles.
- Brazos relajados a los lados y fondo despejado.
- Debe aparecer una sola persona en la imagen.

### Vista lateral

- Utilizar el perfil izquierdo, que coincide con los landmarks empleados durante
  el entrenamiento.
- Incluir cabeza, hombro, tronco, cadera y rodilla.
- Mirar al frente sin girar el tronco hacia la cámara.
- Debe aparecer una sola persona en la imagen.

### Cámara manos libres

- La cuenta regresiva comienza al abrirse la cámara.
- La foto se captura automáticamente después de 5 segundos.
- Espacio o Enter captura antes.
- Esc o cerrar la ventana cancela.
- La vista previa se muestra como espejo, pero el modelo recibe la orientación real.

Las fotografías se codifican en memoria y no se guardan como archivos temporales.

## Flujo del modelo

```text
Imagen posterior + imagen lateral
          |
          v
Validación técnica local
          |
          v
MediaPipe Pose (33 landmarks)
          |
          +--> 3 características posteriores --> modelo_posterior.pkl
          |
          +--> 2 características laterales ----> modelo_lateral.pkl
          |
          v
Adaptación de etiquetas a lenguaje no diagnóstico
          |
          v
Una respuesta preventiva + guía visual de pose
```

La “coincidencia técnica” mostrada corresponde al valor máximo devuelto por
`predict_proba()` del Random Forest. No representa certeza médica ni una
probabilidad clínica.

## Modo de demostración opcional

El modelo real es el modo predeterminado. La simulación solo se activa de forma
explícita y nunca funciona como reemplazo silencioso ante un error:

```powershell
$env:POSTURAIA_ANALYSIS_MODE="mock"
& .\.venv-modelo\Scripts\python.exe main.py
```

Para regresar al modelo real:

```powershell
Remove-Item Env:POSTURAIA_ANALYSIS_MODE -ErrorAction SilentlyContinue
```

## Archivos principales

- `main.py`: interfaz y navegación Flet.
- `real_analysis_service.py`: MediaPipe, características, modelos y adaptación.
- `analysis_service.py`: contrato, presentación y simulador opcional.
- `image_validation.py`: validación técnica de las imágenes.
- `camera_capture.py`: captura local con OpenCV.
- `model_assets/`: copia portable de los dos checkpoints.
- `tests/`: pruebas del flujo, características e integración.

## Ejecutar pruebas

Pruebas unitarias:

```powershell
& .\.venv-modelo\Scripts\python.exe -m unittest discover -s tests -v
```

Prueba integral opcional con imágenes del dataset externo:

```powershell
$env:POSTURAIA_RUN_MODEL_TESTS="1"
& .\.venv-modelo\Scripts\python.exe -m unittest discover -s tests -v
```

## Limitaciones verificadas

Los checkpoints ejecutan inferencia real, pero sus métricas guardadas son bajas:
aproximadamente 63.1 % en la vista posterior y 30.4 % en la lateral. El dataset
también documenta imágenes antiguas duplicadas con etiquetas contradictorias.

Por esa razón, la app los identifica como **modelos experimentales**, evita
presentar las clases como diagnósticos y recomienda evaluación profesional ante
dolor, preocupación o cambios visibles de postura.

Incluso cuando ambos modelos seleccionan su clase interna normal, la app muestra
un resultado **no concluyente** y no afirma que la espalda esté sana. El filtro de
orientación separa perfil y no perfil, pero no puede distinguir de forma fiable
una espalda de una fotografía frontal ni confirmar que haya una sola persona;
las instrucciones de captura deben respetarse estrictamente.

## Privacidad y alcance médico

Todo el flujo actual funciona localmente. La aplicación no sube las imágenes, no
usa APIs externas y no recopila datos personales. La guía con landmarks indica
qué pose detectó MediaPipe; no señala lesiones, curvaturas ni mediciones clínicas.
