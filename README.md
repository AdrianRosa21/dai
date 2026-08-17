# PosturaIA - Aplicación Flet de Rodrigo Rosa

Prototipo educativo de una aplicación de orientación preventiva sobre la
postura. Solicita dos fotografías, una posterior y otra lateral, valida
técnicamente las imágenes de forma local y presenta un resultado simulado.

## Qué incluye

- Flujo guiado: preparación, vista posterior, vista lateral, revisión y resultado.
- Dos opciones independientes para cada vista: subir una imagen o usar la cámara.
- Captura manos libres con cuenta regresiva automática de 5 segundos.
- Validación real del archivo: formato, decodificación, tamaño, resolución,
  iluminación, contraste y nitidez.
- Mensajes específicos cuando una imagen no puede aceptarse.
- Vista previa y resumen de calidad técnica.
- Servicio de análisis simulado, determinista y claramente identificado.
- Imagen posterior anotada que simula una salida visual del futuro modelo.
- Avisos de privacidad y seguridad médica.
- Arquitectura preparada para conectar el modelo del compañero.

Las imágenes se procesan en el equipo. La app no tiene llamadas de red,
funciones de subida ni almacenamiento propio.

## Cómo iniciar

La opción más sencilla es hacer doble clic en:

    INICIAR_POSTURAIA.bat

La primera ejecución crea un entorno local e instala las dependencias. Las
siguientes ejecuciones abren la app directamente.

También puede iniciarse desde PowerShell:

    cd C:\Users\adria\OneDrive\Escritorio\PosturaIA_Rodrigo
    .\.venv\Scripts\python.exe main.py

Las dos formas de ejecución de Flet están soportadas:

    .\.venv\Scripts\python.exe main.py
    .\.venv\Scripts\flet.exe run main.py

Si primero activa el entorno con:

    .\.venv\Scripts\Activate.ps1

puede usar los comandos cortos:

    python main.py
    flet run main.py

El comando correcto de la CLI es flet run main.py. La forma python main.py
también funciona porque main.py llama directamente a ft.run.

## Uso de la cámara

Flet no incluye un control nativo de cámara de escritorio, por eso la captura se
realiza con OpenCV en una ventana local:

- Al abrirse la cámara comienza una cuenta regresiva de 5 segundos.
- Al llegar a cero la fotografía se toma automáticamente.
- Espacio o Enter permite capturar antes.
- Esc o cerrar la ventana cancela.

Esto permite que una persona presione el botón y luego se coloque de espalda o
de perfil sin mantener las manos sobre el equipo. La vista previa se muestra
como espejo para que sea cómoda, pero la fotografía entregada al modelo conserva
la orientación real.

La fotografía capturada se codifica en memoria. No se guarda como archivo.

## Resultado simulado

El escenario predeterminado es possible_postural_signs y muestra el texto:

“Se identificaron posibles signos de asimetría postural. Se recomienda realizar
una evaluación con un profesional de la salud.”

Para probar otros flujos de demostración desde PowerShell:

    $env:POSTURAIA_DEMO_RESULT="no_evident_signs"
    .\.venv\Scripts\python.exe main.py

o:

    $env:POSTURAIA_DEMO_RESULT="inconclusive"
    .\.venv\Scripts\python.exe main.py

Estos escenarios siguen siendo simulados y nunca deben interpretarse como una
evaluación clínica.

Además del texto, MockAnalysisService devuelve una imagen JPEG anotada a partir
de la vista posterior. Las líneas y puntos son fijos, ilustrativos y llevan una
marca visible de simulación. No representan detecciones, medidas ni regiones
identificadas por IA.

## Integración del modelo real

El punto de conexión está en analysis_service.py. La interfaz espera un servicio
con esta forma:

    class MiModelo:
        async def analyze(self, posterior: bytes, lateral: bytes) -> ModelResponse:
            respuesta_unica, imagen_anotada = ejecutar_modelo(
                posterior,
                lateral,
            )
            return adapt_single_model_response(
                respuesta_unica,
                annotated_image=imagen_anotada,
            )

Después, en main.py se reemplaza:

    self.analyzer = MockAnalysisService()

por:

    self.analyzer = MiModelo()

La respuesta ideal del modelo es uno de estos códigos:

- possible_postural_signs
- no_evident_signs
- inconclusive

Si el modelo devuelve una única oración, adapt_single_model_response la convierte
al contrato de la app. Ante una respuesta desconocida, el sistema elige
inconclusive para no inventar una conclusión.

### Contrato de la imagen devuelta

El campo opcional ModelResponse.annotated_image recibe bytes de una imagen JPG o
PNG. La interfaz la muestra automáticamente en la pantalla de resultado.

Reglas recomendadas para el modelo real:

- Usar la vista posterior como base de la visualización.
- Devolver bytes decodificables, no una ruta local ni una URL.
- Corregir orientación EXIF antes de dibujar.
- Limitar el lado mayor a aproximadamente 1600 píxeles.
- Mantener la imagen en memoria y no crear archivos temporales innecesarios.
- Devolver None si el análisis es inconcluso o no puede producir la imagen.
- No dibujar ángulos, gravedad o diagnósticos sin evidencia validada.

Si el modelo se conecta a un servicio externo, deberán actualizarse los avisos
de privacidad de la interfaz porque actualmente afirman que no existen envíos.

## Archivos principales

- main.py: interfaz y navegación Flet.
- image_validation.py: validación técnica local.
- camera_capture.py: captura local con OpenCV.
- analysis_service.py: simulación, adaptador y mensajes del resultado.
- models.py: estructuras compartidas.
- assets/: ilustraciones SVG locales.
- tests/: pruebas de validación y contrato del análisis.

## Ejecutar pruebas

Desde la carpeta del proyecto:

    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

## Alcance médico

La aplicación muestra una orientación simulada sobre posibles asimetrías o
problemas posturales visibles de la espalda. No identifica enfermedades ni ofrece
diagnósticos médicos. Una evaluación real requiere atención profesional; el
modelo de IA definitivo todavía no está integrado.
