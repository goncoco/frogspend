# Frogspend 🐸

Gestor de finanzas personales para una sola persona, pensado para tenerlo en tu propio servidor. Trae los movimientos de tus bancos (por CSV o cada día por [Enable Banking](https://enablebanking.com)), tú los clasificas de uno en uno desde el móvil y te enseña en qué se va el dinero y quién te debe qué.

No hay IA ni nada que clasifique por su cuenta. Las reglas las creas tú ("este concepto, siempre a Super") y todo cambio queda en un historial que no se borra.

<p align="center">
  <img src="docs/img/clasificar.png" width="260" alt="Pantalla Clasificar: un movimiento pendiente con sus categorías">
  <img src="docs/img/inicio.png" width="260" alt="Pantalla Inicio: ahorro del mes y gasto por categoría">
  <img src="docs/img/personas.png" width="260" alt="Pantalla Personas: lo que te deben y lo que debes">
</p>

<sub>Capturas con datos inventados.</sub>

## Qué hace

- **Clasificar.** Un movimiento por pantalla. Eliges categoría, marcas si es un traspaso entre tus cuentas o divides el gasto con otras personas ("pagué la cena de tres, Ana y Juan me deben su parte").
- **Personas.** El saldo con cada persona sale de lo que has dividido y de los Bizums o transferencias que te hacen. Un Bizum de un amigo que te devuelve la cena no cuenta como ingreso.
- **Inicio.** Ahorro del mes, gasto por categoría y la evolución de los últimos meses. Los traspasos entre tus cuentas no cuentan como gasto ni como ingreso.
- **Historial.** Todo lo clasificado, con buscador, filtros y la línea de tiempo de cada movimiento. Puedes reclasificar y deshacer.
- **Ajustes.** Reglas por concepto exacto, categorías con su color e icono, importar CSV y el sync con los bancos.

## Antes de instalar

**Bancos.** Hoy solo funciona con **imagin** (CaixaBank) y **Revolut**, en España. Son los parsers de CSV que hay y las dos cuentas que crea la instalación. Otro banco necesita su parser y su entrada en `api/app/seed.py` y en `api/app/routers/banks.py`.

**Idioma.** La app y el código están en español.

**Un solo usuario y nada expuesto a internet.** La app no tiene cuentas de usuario, solo un token compartido. Está pensada para escuchar en `127.0.0.1` y llegar a ella por una red privada, como [Tailscale](https://tailscale.com). No la publiques en internet tal cual.

**HTTPS.** Lo necesitas para abrirla en el móvil como app y para que el banco pueda volver a ella después de autorizar. Con Tailscale, `tailscale serve` te da HTTPS con certificado válido sin abrir puertos.

Requisitos: un servidor Linux con Docker y Docker Compose. Con 1 GB de RAM libre sobra.

## Instalación

```bash
git clone https://github.com/goncoco/frogspend.git
cd frogspend
cp .env.example .env
chmod 600 .env
```

Rellena `.env`. Como mínimo `POSTGRES_PASSWORD` y `API_TOKEN` (puedes generarlos con `openssl rand -hex 24`). El `API_TOKEN` es lo que te pedirá la app al entrar.

```bash
docker compose up -d --build
docker compose exec api alembic upgrade head   # crea las tablas y las categorías
docker compose exec api python -m app.cli seed  # crea las cuentas imagin y revolut
```

La app queda en `http://127.0.0.1:8000`. Para llegar desde el móvil con Tailscale:

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:8000
```

Abre `https://<tu-máquina>.<tu-tailnet>.ts.net` en el móvil, pega el token y, si quieres, añádela a la pantalla de inicio.

## Primeros movimientos: importar un CSV

Descarga el extracto de tu banco y súbelo en **Ajustes › Importar**:

- **imagin:** el extracto de movimientos de la cuenta en CSV (el Excel no se lee).
- **Revolut:** el extracto de la cuenta en CSV, con la app en inglés o en español.

Puedes subir el mismo fichero dos veces sin miedo: no duplica nada. Si el formato no es el que espera, el import falla con un error en lugar de meter datos mal leídos.

Desde la terminal también vale: `docker compose exec api python -m app.cli import data/<fichero.csv>` (la carpeta `data/` del repo se monta en el contenedor y git la ignora).

Con esto ya puedes usar la app. El sync con el banco es opcional.

## Sync diario con Enable Banking (opcional)

Enable Banking es un proveedor regulado de acceso a cuentas (PSD2). Para uso personal, sin contrato, puedes conectar tus propias cuentas a una aplicación tuya en modo restringido.

1. **Crea tu cuenta** en [enablebanking.com](https://enablebanking.com/sign-in/) y entra en el Control Panel.
2. **Registra una aplicación** en *API applications*:
   - Entorno: **Production**.
   - Redirect URL: la dirección HTTPS de tu app seguida de `/eb/callback`, por ejemplo `https://frogspend.tu-tailnet.ts.net/eb/callback`.
   - Al enviar el formulario, el navegador descarga la clave privada. El nombre del fichero (`xxxxxxxx-xxxx-....pem`) es el ID de la aplicación.
3. **Activa la aplicación** con el botón *Activate by linking accounts* y vincula tus cuentas de imagin y de Revolut. A partir de ahí solo puede leer esas cuentas.
4. **Pon la clave en el servidor**, fuera del repo:
   ```bash
   mkdir -p ~/.secrets/finanzas && chmod 700 ~/.secrets/finanzas
   mv <APP_ID>.pem ~/.secrets/finanzas/ && chmod 600 ~/.secrets/finanzas/<APP_ID>.pem
   ```
   y en `.env` pon `EB_APP_ID=<APP_ID>` y `EB_REDIRECT_URL` con la misma URL que registraste. Reinicia con `docker compose up -d`.
5. **Autoriza cada banco** desde la app: **Ajustes › Bancos › Reautorizar**. Te lleva al banco, das el permiso y vuelves a la app. El permiso dura unos 180 días y la app avisa cuando le queda poco.
6. **Enciende el sync** en esa misma pantalla (**Encender sync**). La cuenta tiene que tener al menos un CSV importado: el sync empieza el día siguiente al último movimiento del CSV, así no hay huecos ni duplicados. imagin solo da los últimos 90 días, así que el CSV tiene que ser reciente.
7. **Prográmalo una vez al día** con cron:
   ```bash
   crontab -e
   # 15 6 * * * /ruta/a/frogspend/bin/sync
   ```
   El log queda en `~/logs/finanzas-sync.log`. Los fallos se ven también en Ajustes › Bancos.

**Ojo con imagin:** corta tras unas cuatro consultas al día por consentimiento (es el límite de PSD2 cuando no estás tú delante). Por eso la app hace una sola pasada al día por cuenta y no reintenta. Si pulsas Sincronizar a mano, el cron de ese día ya no llama.

## Copias de seguridad

```bash
bin/backup-db        # dump comprimido en ~/backups/finanzas/, guarda 14 días
bin/verify-dump      # restaura el último dump en una base temporal y compara recuentos
```

Ponlo en cron (por ejemplo `30 3 * * * /ruta/a/frogspend/bin/backup-db`) y copia esos dumps fuera del servidor de vez en cuando. Con `--taildrop <dispositivo>` lo envía además a otro dispositivo de tu tailnet. La clave de Enable Banking no va en la copia: si la pierdes, registras otra aplicación.

## Actualizar

```bash
git pull
docker compose up -d --build
docker compose exec api alembic upgrade head
```

Haz un `bin/backup-db` antes.

## Desarrollo

Backend en FastAPI, SQLAlchemy 2 y Alembic sobre Postgres 16. Frontend en React con Vite, sin librerías de gráficas. Puedes levantar un entorno de desarrollo al lado del de producción con otros puertos:

```bash
# en el .env del checkout de desarrollo: API_PORT=8100, DB_PORT=5434 y EB_SECRETS_DIR=<carpeta vacía>
docker compose -p finanzas-dev up -d --build
docker compose -p finanzas-dev exec api alembic upgrade head
docker compose -p finanzas-dev run --rm -v ./api:/srv/api api pytest
docker compose -p finanzas-dev run --rm -v ./api:/srv/api api python -m tests.devdata   # datos inventados
cd frontend && npm ci && API_PROXY_TARGET=http://127.0.0.1:8100 npm run dev
cd frontend && npx vitest run
```

Con `EB_SECRETS_DIR` apuntando a una carpeta vacía ningún botón llega a llamar al banco.

Algunas reglas que sigue el código:

- El esquema solo cambia con migraciones de Alembic.
- Importar es idempotente y los parsers fallan con un error ante cualquier formato inesperado.
- La interfaz, el sync y la CLI escriben por los mismos endpoints de la API.
- Los traspasos entre cuentas propias quedan fuera de toda estadística.
- El historial de clasificaciones solo crece: nunca se edita ni se borra un evento.

Los comentarios del código citan a veces una spec de diseño y unas notas de decisiones que no están en este repo.

## Licencia

[MIT](LICENSE)
