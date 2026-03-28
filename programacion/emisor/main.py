from machine import Pin, ADC, I2C, PWM
import ssd1306
import time
import json
import network
import espnow
import ubinascii

# =========================
# ESPNOW CONFIGURACIÓN
# =========================
sta = network.WLAN(network.STA_IF)
sta.active(True)
sta.disconnect()

e = espnow.ESPNow()
e.active(True)

# MAC del receptor (el que controla los motores)
MAC_RECEPTOR = b'\xf4\x12\xfa\xce\xcf\xbc'  # CAMBIAR POR LA MAC DEL RECEPTOR

e.add_peer(MAC_RECEPTOR)

# Variables para comunicación
ultimo_recibido = time.time()
TIMEOUT_ESPNOW = 5
estado_conexion = "DESCONECTADO"
intentos_fallidos = 0

# =========================
# ALMACENAMIENTO NO VOLÁTIL
# =========================
CONFIG_FILE = "config.json"

def cargar_configuracion():
    config_por_defecto = {
        "cintas_velocidad": 700,
        "cintas_tiempo": 5.0,
        "compuerta_velocidad": 700,
        "compuerta_cerrar": 1.2,
        "compuerta_abrir": 0.9,
        "giro_velocidad": 700,
        "giro_tiempo": 2.0,
        "tiempo_espera": 1.0,
        "umbral_joy": 400,
        "volumen_buzzer": 800,
        "frecuencia_buzzer": 3000
    }
    
    try:
        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)
            print("Configuración cargada desde memoria")
            return config
    except:
        print("Usando configuración por defecto")
        return config_por_defecto

def guardar_configuracion(config):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f)
            print("Configuración guardada")
            return True
    except Exception as e:
        print("Error al guardar configuración:", e)
        return False

# =========================
# OLED
# =========================
i2c = I2C(0, scl=Pin(6), sda=Pin(5))
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

# =========================
# JOYSTICK
# =========================
joy_y = ADC(Pin(2))
joy_y.atten(ADC.ATTN_11DB)

# =========================
# BUZZER
# =========================
buzzer = PWM(Pin(7))

# Variables de configuración
cintas_velocidad = 700
cintas_tiempo = 5.0
compuerta_velocidad = 700
compuerta_cerrar = 1.2
compuerta_abrir = 0.9
giro_velocidad = 700
giro_tiempo = 2.0
tiempo_espera = 1.0
margen = 400
buzzer_volumen = 800
buzzer_frecuencia = 3000

def beep():
    buzzer.freq(buzzer_frecuencia)
    buzzer.duty(buzzer_volumen)
    time.sleep(0.05)
    buzzer.duty(0)

def beep_largo():
    buzzer.freq(buzzer_frecuencia)
    buzzer.duty(buzzer_volumen)
    time.sleep(0.2)
    buzzer.duty(0)

def beep_error():
    for _ in range(3):
        buzzer.freq(2000)
        buzzer.duty(buzzer_volumen)
        time.sleep(0.1)
        buzzer.duty(0)
        time.sleep(0.1)

def leer_promedio(n=8):
    return sum(joy_y.read() for _ in range(n)) // n

# =========================
# CALIBRACIÓN
# =========================
oled.fill(0)
oled.text("Calibrando...", 0, 20)
oled.show()
time.sleep(2)

mac_local = ubinascii.hexlify(sta.config('mac')).decode()
oled.fill(0)
oled.text("MAC:", 0, 20)
oled.text(mac_local[:12], 0, 35)
oled.text("Listo!", 0, 50)
oled.show()
time.sleep(2)

config = cargar_configuracion()

cintas_velocidad = config.get("cintas_velocidad", 700)
cintas_tiempo = config.get("cintas_tiempo", 5.0)
compuerta_velocidad = config.get("compuerta_velocidad", 700)
compuerta_cerrar = config.get("compuerta_cerrar", 1.2)
compuerta_abrir = config.get("compuerta_abrir", 0.9)
giro_velocidad = config.get("giro_velocidad", 700)
giro_tiempo = config.get("giro_tiempo", 2.0)
tiempo_espera = config.get("tiempo_espera", 1.0)
margen = config.get("umbral_joy", 400)
buzzer_volumen = config.get("volumen_buzzer", 800)
buzzer_frecuencia = config.get("frecuencia_buzzer", 3000)

centro = sum(joy_y.read() for _ in range(50)) // 50
CENTRO_MIN = centro - margen
CENTRO_MAX = centro + margen

beep()
time.sleep(0.2)
beep()

# =========================
# PRODUCCIÓN
# =========================
produccion_actual = 0
meta_produccion = 100
estado_receptor = "STOP"

# =========================
# FUNCIONES ESPNOW
# =========================
def enviar_config():
    global intentos_fallidos, estado_conexion
    
    datos = {
        "tipo": "config",
        "cintas_velocidad": cintas_velocidad,
        "cintas_tiempo": cintas_tiempo,
        "compuerta_velocidad": compuerta_velocidad,
        "compuerta_cerrar": compuerta_cerrar,
        "compuerta_abrir": compuerta_abrir,
        "giro_velocidad": giro_velocidad,
        "giro_tiempo": giro_tiempo,
        "tiempo_espera": tiempo_espera,
        "meta_produccion": meta_produccion
    }
    
    try:
        e.send(MAC_RECEPTOR, json.dumps(datos))
        intentos_fallidos = 0
        if estado_conexion != "CONECTADO":
            estado_conexion = "CONECTADO"
            beep()
        print("📤 Config enviada")
        return True
    except Exception as err:
        intentos_fallidos += 1
        if intentos_fallidos >= 3:
            estado_conexion = "ERROR"
            beep_error()
        print("Error al enviar:", err)
        return False

def enviar_comando(comando):
    datos = {
        "tipo": "comando",
        "comando": comando
    }
    try:
        e.send(MAC_RECEPTOR, json.dumps(datos))
        print(f"📤 Comando {comando} enviado")
        return True
    except Exception as err:
        print("Error al enviar comando:", err)
        return False

def recibir_datos():
    global produccion_actual, estado_receptor, ultimo_recibido, estado_conexion, meta_produccion
    
    try:
        host, msg = e.recv(0)
        
        if msg:
            ultimo_recibido = time.time()
            if estado_conexion != "CONECTADO":
                estado_conexion = "CONECTADO"
                beep()
            datos = json.loads(msg)
            
            print("📥 Recibido:", datos)
            
            if datos.get("tipo") == "estado":
                if "produccion_actual" in datos:
                    produccion_actual = datos["produccion_actual"]
                    print(f"📊 Producción actualizada: {produccion_actual}")
                if "estado" in datos:
                    estado_receptor = datos["estado"]
                if "meta_produccion" in datos:
                    meta_produccion = datos["meta_produccion"]
                
                # Actualizar pantalla inmediatamente
                draw()
                
            return True
    except Exception as e:
        return False
    return False

def verificar_timeout():
    global estado_conexion, ultimo_recibido
    if time.time() - ultimo_recibido > TIMEOUT_ESPNOW:
        if estado_conexion != "TIMEOUT":
            estado_conexion = "TIMEOUT"
            beep_largo()
            print("⚠️ Timeout: No se reciben datos")
        return False
    return True

# =========================
# MENÚ
# =========================
menu = [
    "INICIAR",
    "DETENER",
    "Produccion",
    "Meta",
    "Espera",
    "Cintas",
    "Compuerta",
    "Giro",
    "Config",
    "ESPNOW"
]

config_items = [
    {"nombre": "Umbral Joy", "var": "margen", "min": 200, "max": 600, "step": 10},
    {"nombre": "Volumen", "var": "buzzer_volumen", "min": 0, "max": 1023, "step": 50},
    {"nombre": "Frecuencia", "var": "buzzer_frecuencia", "min": 500, "max": 5000, "step": 100},
    {"nombre": "Guardar", "var": None},
    {"nombre": "Restaurar", "var": None},
    {"nombre": "VOLVER", "var": None}
]

espnow_items = [
    {"nombre": "Enviar Config", "accion": "enviar"},
    {"nombre": "Timeout: " + str(TIMEOUT_ESPNOW) + "s", "var": "timeout", "min": 2, "max": 30, "step": 1},
    {"nombre": "Ver MAC", "accion": "ver_mac"},
    {"nombre": "VOLVER", "accion": "volver"}
]

# =========================
# ESTADOS
# =========================
estado_ui = "MAIN"
idx = 0
idx_sub = 0
estado_joy = "CENTRO"
ultimo_movimiento = 0
btn = Pin(3, Pin.IN, Pin.PULL_DOWN)
last_btn = 0
scroll_offset = 0
max_visible = 5
ultimo_envio = time.time()
INTERVALO_ENVIO = 2
cambios_pendientes = False

# =========================
# FORMATO
# =========================
def fmt(val):
    if isinstance(val, float):
        return "{:.2f}s".format(val)
    return str(int(val))

def obtener_valor_variable(nombre_var):
    if nombre_var == "margen":
        return margen
    elif nombre_var == "buzzer_volumen":
        return buzzer_volumen
    elif nombre_var == "buzzer_frecuencia":
        return buzzer_frecuencia
    return 0

def asignar_valor_variable(nombre_var, valor):
    global margen, buzzer_volumen, buzzer_frecuencia, CENTRO_MIN, CENTRO_MAX, centro
    if nombre_var == "margen":
        margen = valor
        CENTRO_MIN = centro - margen
        CENTRO_MAX = centro + margen
    elif nombre_var == "buzzer_volumen":
        buzzer_volumen = valor
    elif nombre_var == "buzzer_frecuencia":
        buzzer_frecuencia = valor

def guardar_todos_parametros():
    global cintas_velocidad, cintas_tiempo, compuerta_velocidad
    global compuerta_cerrar, compuerta_abrir, giro_velocidad, giro_tiempo
    global tiempo_espera, margen, buzzer_volumen, buzzer_frecuencia
    
    config_guardar = {
        "cintas_velocidad": cintas_velocidad,
        "cintas_tiempo": cintas_tiempo,
        "compuerta_velocidad": compuerta_velocidad,
        "compuerta_cerrar": compuerta_cerrar,
        "compuerta_abrir": compuerta_abrir,
        "giro_velocidad": giro_velocidad,
        "giro_tiempo": giro_tiempo,
        "tiempo_espera": tiempo_espera,
        "umbral_joy": margen,
        "volumen_buzzer": buzzer_volumen,
        "frecuencia_buzzer": buzzer_frecuencia
    }
    if guardar_configuracion(config_guardar):
        oled.fill(0)
        oled.text("CONFIGURACION", 0, 20)
        oled.text("GUARDADA!", 0, 35)
        oled.show()
        time.sleep(1)
        return True
    return False

def restaurar_valores_defecto():
    global cintas_velocidad, cintas_tiempo, compuerta_velocidad
    global compuerta_cerrar, compuerta_abrir, giro_velocidad, giro_tiempo
    global tiempo_espera, margen, buzzer_volumen, buzzer_frecuencia
    global CENTRO_MIN, CENTRO_MAX
    
    cintas_velocidad = 700
    cintas_tiempo = 5.0
    compuerta_velocidad = 700
    compuerta_cerrar = 1.2
    compuerta_abrir = 0.9
    giro_velocidad = 700
    giro_tiempo = 2.0
    tiempo_espera = 1.0
    margen = 400
    buzzer_volumen = 800
    buzzer_frecuencia = 3000
    
    centro_temp = sum(joy_y.read() for _ in range(50)) // 50
    CENTRO_MIN = centro_temp - margen
    CENTRO_MAX = centro_temp + margen
    
    oled.fill(0)
    oled.text("VALORES", 0, 20)
    oled.text("RESTAURADOS", 0, 35)
    oled.show()
    time.sleep(1)

# =========================
# UI
# =========================
def draw():
    global scroll_offset
    
    oled.fill(0)

    if estado_conexion == "CONECTADO":
        oled.text("CONECTADO", 0, 0)
    elif estado_conexion == "TIMEOUT":
        oled.text("TIMEOUT", 0, 0)
    elif estado_conexion == "ERROR":
        oled.text("ERROR", 0, 0)
    else:
        oled.text("DESCONECTADO", 0, 0)
    
    if estado_receptor != "STOP":
        oled.text(estado_receptor[:8], 80, 0)

    if estado_ui == "MAIN":
        if idx < scroll_offset:
            scroll_offset = idx
        elif idx >= scroll_offset + max_visible:
            scroll_offset = idx - max_visible + 1
        
        for i in range(max_visible):
            menu_idx = scroll_offset + i
            if menu_idx >= len(menu):
                break
            y = 12 + i * 10
            if menu_idx == idx:
                oled.text(">", 0, y)
            item = menu[menu_idx]
            if item == "Produccion":
                oled.text(f"{item}:{produccion_actual}", 10, y)
            elif item == "Meta":
                oled.text(f"{item}:{meta_produccion}", 10, y)
            elif item == "Espera":
                oled.text(f"{item}:{fmt(tiempo_espera)}", 10, y)
            else:
                oled.text(item, 10, y)
        
        if scroll_offset > 0:
            oled.text("^", 120, 12)
        if scroll_offset + max_visible < len(menu):
            oled.text("v", 120, 52)

    elif estado_ui == "SUB":
        oled.text(menu[idx], 0, 0)
        
        if menu[idx] == "Cintas":
            items = ["Velocidad", "Tiempo", "VOLVER"]
            valores = [cintas_velocidad, fmt(cintas_tiempo)]
        elif menu[idx] == "Compuerta":
            items = ["Velocidad", "Cerrar", "Abrir", "VOLVER"]
            valores = [compuerta_velocidad, fmt(compuerta_cerrar), fmt(compuerta_abrir)]
        elif menu[idx] == "Giro":
            items = ["Velocidad", "Tiempo", "VOLVER"]
            valores = [giro_velocidad, fmt(giro_tiempo)]
        elif menu[idx] == "Config":
            items = [c["nombre"] for c in config_items]
            valores = []
            for c in config_items:
                if c["var"]:
                    valores.append(obtener_valor_variable(c["var"]))
                else:
                    valores.append("")
        elif menu[idx] == "ESPNOW":
            items = [c["nombre"] for c in espnow_items]
            valores = []
            for c in espnow_items:
                if c["nombre"].startswith("Timeout"):
                    valores.append(str(TIMEOUT_ESPNOW))
                else:
                    valores.append("")
        else:
            items = ["VOLVER"]
            valores = [""]
        
        for i in range(min(len(items), 4)):
            y = 12 + i * 12
            if i == idx_sub:
                oled.text(">", 0, y)
            if i < len(valores) and valores[i] != "":
                oled.text(f"{items[i]}:{fmt_config_val(valores[i])}", 10, y)
            else:
                oled.text(items[i], 10, y)

    elif estado_ui == "EDIT":
        sel = menu[idx]

        if sel == "Meta":
            oled.text("META", 0, 0)
            oled.text(str(meta_produccion), 0, 30)
            oled.text("(No se guarda)", 0, 50)

        elif sel == "Espera":
            oled.text("ESPERA", 0, 0)
            oled.text(fmt(tiempo_espera), 0, 30)

        elif sel == "ESPNOW":
            item = espnow_items[idx_sub]
            oled.text("ESPNOW", 0, 0)
            oled.text(item["nombre"], 0, 20)
            if item["nombre"].startswith("Timeout"):
                oled.text(str(TIMEOUT_ESPNOW) + "s", 0, 40)
            elif item["nombre"] == "Ver MAC":
                oled.text(mac_local[:12], 0, 40)
                oled.text(mac_local[12:], 0, 50)
            else:
                oled.text("Presiona OK", 0, 40)

        else:
            oled.text("EDITAR", 0, 0)
            if sel == "Cintas":
                if idx_sub == 0:
                    oled.text("Velocidad", 0, 20)
                    oled.text(str(cintas_velocidad), 0, 40)
                else:
                    oled.text("Tiempo", 0, 20)
                    oled.text(fmt(cintas_tiempo), 0, 40)
            elif sel == "Compuerta":
                if idx_sub == 0:
                    oled.text("Velocidad", 0, 20)
                    oled.text(str(compuerta_velocidad), 0, 40)
                elif idx_sub == 1:
                    oled.text("Cerrar", 0, 20)
                    oled.text(fmt(compuerta_cerrar), 0, 40)
                else:
                    oled.text("Abrir", 0, 20)
                    oled.text(fmt(compuerta_abrir), 0, 40)
            elif sel == "Giro":
                if idx_sub == 0:
                    oled.text("Velocidad", 0, 20)
                    oled.text(str(giro_velocidad), 0, 40)
                else:
                    oled.text("Tiempo", 0, 20)
                    oled.text(fmt(giro_tiempo), 0, 40)
            elif sel == "Config":
                item = config_items[idx_sub]
                oled.text(item["nombre"], 0, 20)
                if item["var"]:
                    val = obtener_valor_variable(item["var"])
                    oled.text(str(val), 0, 40)
                elif item["nombre"] == "VOLVER":
                    oled.text("Presiona OK", 0, 40)
                else:
                    oled.text("Presiona OK", 0, 40)

    oled.show()

def fmt_config_val(val):
    if isinstance(val, float):
        return "{:.2f}".format(val)
    return str(val)

# =========================
# LOOP PRINCIPAL
# =========================
ultimo_recibido = time.time()
ultimo_envio = time.time()

while True:
    recibir_datos()
    verificar_timeout()
    
    if time.time() - ultimo_envio > INTERVALO_ENVIO:
        enviar_config()
        ultimo_envio = time.time()

    y = leer_promedio()

    if y < CENTRO_MIN:
        nuevo = "ARRIBA"
    elif y > CENTRO_MAX:
        nuevo = "ABAJO"
    else:
        nuevo = "CENTRO"

    if nuevo != estado_joy and (time.ticks_ms() - ultimo_movimiento) > 200:
        ultimo_movimiento = time.ticks_ms()
        
        if estado_ui == "EDIT":
            sel = menu[idx]

            if sel == "Meta":
                if nuevo == "ARRIBA":
                    meta_produccion = min(600, meta_produccion + 1)
                    beep()
                    cambios_pendientes = True
                elif nuevo == "ABAJO":
                    meta_produccion = max(0, meta_produccion - 1)
                    beep()
                    cambios_pendientes = True

            elif sel == "Espera":
                if nuevo == "ARRIBA":
                    tiempo_espera = min(2.0, tiempo_espera + 0.1)
                    beep()
                    cambios_pendientes = True
                elif nuevo == "ABAJO":
                    tiempo_espera = max(0.3, tiempo_espera - 0.1)
                    beep()
                    cambios_pendientes = True

            elif sel == "ESPNOW":
                item = espnow_items[idx_sub]
                if item["nombre"].startswith("Timeout"):
                    if nuevo == "ARRIBA":
                        TIMEOUT_ESPNOW = min(30, TIMEOUT_ESPNOW + 1)
                        beep()
                        espnow_items[1]["nombre"] = "Timeout: " + str(TIMEOUT_ESPNOW) + "s"
                    elif nuevo == "ABAJO":
                        TIMEOUT_ESPNOW = max(2, TIMEOUT_ESPNOW - 1)
                        beep()
                        espnow_items[1]["nombre"] = "Timeout: " + str(TIMEOUT_ESPNOW) + "s"

            elif sel == "Cintas":
                if idx_sub == 0:
                    if nuevo == "ARRIBA":
                        cintas_velocidad = min(1023, cintas_velocidad + 10)
                        beep()
                        cambios_pendientes = True
                    else:
                        cintas_velocidad = max(0, cintas_velocidad - 10)
                        beep()
                        cambios_pendientes = True
                else:
                    if nuevo == "ARRIBA":
                        cintas_tiempo = min(20.0, cintas_tiempo + 0.1)
                        beep()
                        cambios_pendientes = True
                    else:
                        cintas_tiempo = max(0.1, cintas_tiempo - 0.1)
                        beep()
                        cambios_pendientes = True

            elif sel == "Compuerta":
                if idx_sub == 0:
                    if nuevo == "ARRIBA":
                        compuerta_velocidad = min(1023, compuerta_velocidad + 10)
                        beep()
                        cambios_pendientes = True
                    else:
                        compuerta_velocidad = max(0, compuerta_velocidad - 10)
                        beep()
                        cambios_pendientes = True
                elif idx_sub == 1:
                    if nuevo == "ARRIBA":
                        compuerta_cerrar = min(10.0, compuerta_cerrar + 0.1)
                        beep()
                        cambios_pendientes = True
                    else:
                        compuerta_cerrar = max(0.1, compuerta_cerrar - 0.1)
                        beep()
                        cambios_pendientes = True
                else:
                    if nuevo == "ARRIBA":
                        compuerta_abrir = min(10.0, compuerta_abrir + 0.1)
                        beep()
                        cambios_pendientes = True
                    else:
                        compuerta_abrir = max(0.1, compuerta_abrir - 0.1)
                        beep()
                        cambios_pendientes = True

            elif sel == "Giro":
                if idx_sub == 0:
                    if nuevo == "ARRIBA":
                        giro_velocidad = min(1023, giro_velocidad + 10)
                        beep()
                        cambios_pendientes = True
                    else:
                        giro_velocidad = max(0, giro_velocidad - 10)
                        beep()
                        cambios_pendientes = True
                else:
                    if nuevo == "ARRIBA":
                        giro_tiempo = min(10.0, giro_tiempo + 0.1)
                        beep()
                        cambios_pendientes = True
                    else:
                        giro_tiempo = max(0.1, giro_tiempo - 0.1)
                        beep()
                        cambios_pendientes = True

            elif sel == "Config":
                item = config_items[idx_sub]
                if item["var"]:
                    val_actual = obtener_valor_variable(item["var"])
                    if nuevo == "ARRIBA":
                        nuevo_val = min(item["max"], val_actual + item["step"])
                        asignar_valor_variable(item["var"], nuevo_val)
                        beep()
                        cambios_pendientes = True
                    else:
                        nuevo_val = max(item["min"], val_actual - item["step"])
                        asignar_valor_variable(item["var"], nuevo_val)
                        beep()
                        cambios_pendientes = True

        else:
            if nuevo == "ARRIBA":
                if estado_ui == "MAIN":
                    idx = max(0, idx - 1)
                    beep()
                elif estado_ui == "SUB":
                    idx_sub = max(0, idx_sub - 1)
                    beep()

            elif nuevo == "ABAJO":
                if estado_ui == "MAIN":
                    idx = min(len(menu) - 1, idx + 1)
                    beep()
                elif estado_ui == "SUB":
                    if menu[idx] == "Cintas":
                        max_idx = 2
                    elif menu[idx] == "Compuerta":
                        max_idx = 3
                    elif menu[idx] == "Giro":
                        max_idx = 2
                    elif menu[idx] == "Config":
                        max_idx = len(config_items) - 1
                    elif menu[idx] == "ESPNOW":
                        max_idx = len(espnow_items) - 1
                    else:
                        max_idx = 0
                    idx_sub = min(max_idx, idx_sub + 1)
                    beep()

        estado_joy = nuevo

    # BOTÓN
    if btn.value() == 1 and last_btn == 0:
        beep()

        if estado_ui == "MAIN":
            sel = menu[idx]

            if sel == "INICIAR":
                enviar_comando("start")
                cambios_pendientes = True
            elif sel == "DETENER":
                enviar_comando("stop")
                produccion_actual = 0
                cambios_pendientes = True
            elif sel in ["Meta", "Espera"]:
                estado_ui = "EDIT"
            elif sel in ["Cintas", "Compuerta", "Giro", "Config", "ESPNOW"]:
                estado_ui = "SUB"
                idx_sub = 0

        elif estado_ui == "SUB":
            if menu[idx] == "Config":
                item = config_items[idx_sub]
                if item["nombre"] == "Guardar":
                    guardar_todos_parametros()
                elif item["nombre"] == "Restaurar":
                    restaurar_valores_defecto()
                    cambios_pendientes = True
                elif item["nombre"] == "VOLVER":
                    estado_ui = "MAIN"
                else:
                    estado_ui = "EDIT"
            elif menu[idx] == "ESPNOW":
                item = espnow_items[idx_sub]
                if item["accion"] == "enviar":
                    enviar_config()
                    oled.fill(0)
                    oled.text("Enviando...", 0, 30)
                    oled.show()
                    time.sleep(1)
                elif item["accion"] == "ver_mac":
                    oled.fill(0)
                    oled.text("MAC:", 0, 20)
                    oled.text(mac_local[:12], 0, 35)
                    oled.text(mac_local[12:], 0, 45)
                    oled.show()
                    time.sleep(2)
                elif item["accion"] == "volver":
                    estado_ui = "MAIN"
                else:
                    estado_ui = "EDIT"
            else:
                if menu[idx] == "Cintas" and idx_sub == 2:
                    estado_ui = "MAIN"
                elif menu[idx] == "Compuerta" and idx_sub == 3:
                    estado_ui = "MAIN"
                elif menu[idx] == "Giro" and idx_sub == 2:
                    estado_ui = "MAIN"
                else:
                    estado_ui = "EDIT"

        elif estado_ui == "EDIT":
            estado_ui = "MAIN"
            if cambios_pendientes:
                enviar_config()
                cambios_pendientes = False

        time.sleep(0.2)

    last_btn = btn.value()

    draw()
    time.sleep(0.05)