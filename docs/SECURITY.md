# Seguridad

## Implementado y probado
- **RLS en las 22 tablas** (`enable` + `force`), con políticas para visitante, usuario, editor y propietario. El backend
  ejecuta las consultas de usuario con `set local role authenticated|anon` y `request.jwt.claims`, igual que PostgREST.
  Así la API no puede saltarse RLS por error.
- **Sin credenciales administrativas en el cliente**: el frontend solo usa `NEXT_PUBLIC_SUPABASE_ANON_KEY`. La conexión
  privilegiada vive solo en el backend (workers).
- **Escalada de privilegios**: los roles viven en `user_roles`; solo el propietario los modifica (probado).
- **JWT**: verificación HS256 (secreto del proyecto Supabase) o JWKS (claves asimétricas). Los tokens falsificados se
  rechazan (probado). Los tokens de desarrollo quedan desactivados fuera de `development`/`test`.
- **Inyección de instrucciones desde documentos**: `security/injection.py` marca los fragmentos sospechosos
  (`injection_risk`). El bibliotecario los excluye como evidencia (probado con un documento malicioso). Los agentes
  actuales son deterministas: nunca ejecutan herramientas a partir del contenido. `wrap_untrusted()` delimita los
  documentos para un futuro uso con LLM.
- **Herramientas autorizadas por agente**: `AgentContext.tool()` deniega y audita cualquier herramienta no concedida
  (probado).
- **Citas fabricadas**: un trigger SQL impide registrar evidencias cuyo fragmento no esté en la fuente.
- **Licencias**: no se ingieren documentos cuya licencia no permite extractos (`LicenseBlocked`); si la licencia no permite
  el texto completo, se truncan los fragmentos al mostrarlos.
- **Gasto**: reserva atómica, límites por ejecución, agente, usuario, proveedor y globales (diario y mensual),
  y aprobación explícita del propietario por encima del umbral.
- **Cabeceras**: CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy` (web y API). CORS restringido por configuración.
- **Secretos**: solo por variables de entorno; el panel muestra pistas enmascaradas (`mask_secret`).
- **Sesión solo por cabecera**: la API ignora tokens en la URL (quedarían en registros). Los eventos en vivo se leen con
  `fetch` y `Authorization`.
- **Límite de peticiones** por IP y de investigaciones por usuario y hora. La IP se toma de la cabecera que fija el proxy
  de confianza (`CDD_CLIENT_IP_HEADER`), no de `X-Forwarded-For`, que el cliente puede falsificar.
- **Errores internos**: se registran en el servidor; el cliente recibe un mensaje genérico.
- **Aprobación de gasto**: se vuelve a comprobar al reanudar, así un reinicio no puede saltársela.

## Riesgos conocidos y pendientes
- El límite de peticiones por IP vive en memoria: sirve para un único proceso (el despliegue actual). Con varias
  instancias haría falta un almacén compartido.
- El clasificador de inyección es heurístico (expresiones regulares) y tiene falsos negativos.
- No se ha hecho una auditoría externa ni pruebas de penetración.
