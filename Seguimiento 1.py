from machine import Pin, PWM, I2C, mem32   # Importa clases/funciones de MicroPython: Pin (GPIO), PWM (buzzer), I2C (no se usa aquí), mem32 (acceso directo a registros)
import time, random                        # time para delays/temporización; random para aleatoriedad

# -------------------------------
# HARDWARE
# -------------------------------
# LEDs
LED_PINS = [25, 33, 4]                     # Define los pines de los 3 LEDs: LED1→GPIO25, LED2→GPIO33, LED3→GPIO4
leds = [Pin(p, Pin.OUT) for p in LED_PINS] # Crea objetos Pin de salida para cada LED

# Buzzer
buzzer = PWM(Pin(23))                      # Crea un PWM en el GPIO23 para controlar el buzzer
buzzer.duty(0)                             # Inicia el buzzer apagado (duty 0)

# Botones Jugador 1
J1_PINS = [26, 27, 34, 12]                 # Pines para los 4 botones del Jugador 1 (3 LEDs + BUZZ objetivo)
j1_btns = [Pin(p, Pin.IN, Pin.PULL_DOWN)   # Crea pines de entrada con resistencia de pull-down
            for p in J1_PINS]

# Botones Jugador 2
J2_PINS = [16, 17, 5, 18]                  # Pines para los 4 botones del Jugador 2
j2_btns = [Pin(p, Pin.IN, Pin.PULL_DOWN)   # Entradas con pull-down
            for p in J2_PINS]

# Botones extras
BTN_START = Pin(13, Pin.IN, Pin.PULL_DOWN) # Botón de inicio (azul) en GPIO13
BTN_STOP  = Pin(2,  Pin.IN, Pin.PULL_DOWN) # Botón de parar/jugador interrumpe (gris) en GPIO2
BTN_IRQ   = Pin(19, Pin.IN, Pin.PULL_DOWN) # Botón con interrupción (blanco) en GPIO19

# Interrupción para el botón blanco
# (doble detección: polling + IRQ, para compatibilidad Wokwi y hardware real)
irq_pressed = False                        # Flag que indica si la IRQ detectó pulsación
last_irq_time = 0                          # Marca de tiempo del último evento IRQ para debounce

def on_irq_btn(pin):                       # Manejador de la interrupción del botón blanco
    global irq_pressed, last_irq_time      # Usa las variables globales
    now = time.ticks_ms()                  # Obtiene tiempo actual en ms
    if time.ticks_diff(now, last_irq_time) < 300:  # Si pasaron menos de 300ms, ignora (debounce)
        return
    last_irq_time = now                    # Actualiza el último tiempo válido
    irq_pressed = True                     # Marca que hubo pulsación por IRQ

BTN_IRQ.irq(trigger=Pin.IRQ_RISING,        # Configura la interrupción: dispara en flanco ascendente
             handler=on_irq_btn)           # y usa on_irq_btn como manejador

# -------------------------------
# ESTADO DE JUEGO
# -------------------------------
puntaje = {"J1": 0, "J2": 0}               # Diccionario de puntajes por jugador
ronda = 0                                  # Número de ronda actual en juego de reflejos
modo_turbo = False                         # Si True, el juego da puntos x2 y menor espera

# -------------------------------
# FUNCIONES DE UTILIDAD
# -------------------------------
def beep(t_ms=120, f=1000):                # Emite un tono del buzzer por t_ms milisegundos a frecuencia f
    buzzer.freq(f)                         # Configura la frecuencia del PWM
    buzzer.duty(512)                       # Enciende el buzzer con duty ~50% (escala 0-1023)
    time.sleep_ms(t_ms)                    # Espera el tiempo del beep
    buzzer.duty(0)                         # Apaga el buzzer

def clear_outputs():                        # Apaga todos los LEDs y el buzzer
    for l in leds: 
        l.off()
    buzzer.duty(0)

def check_buttons_flanco(btns, estado_anterior):
    """Detecta el flanco de subida (pulsación instantánea) sin bloquear todo el código."""
    for idx, b in enumerate(btns):         # Recorre cada botón y su índice
        actual = b.value()                  # Lee el estado actual (0/1)
        if actual == 1 and estado_anterior[idx] == 0:  # Si pasó de 0 a 1 → flanco de subida
            estado_anterior[idx] = 1       # Actualiza el estado interno
            return idx                      # Devuelve el índice del botón pulsado
        elif actual == 0:                   # Si está suelto
            estado_anterior[idx] = 0       # Asegura el estado interno en 0
    return None                             # Si no hubo flancos, devuelve None

def esperar_boton_menu():
    """Espera AZUL o BLANCO. Detecta blanco por polling + IRQ
    para compatibilidad con Wokwi y hardware real."""
    global irq_pressed
    irq_pressed = False                     # Limpia la bandera de IRQ

    # Asegurar que botones estén sueltos
    while BTN_START.value() == 1 or BTN_IRQ.value() == 1:  # Espera hasta que ambos estén sueltos
        time.sleep_ms(10)
    time.sleep_ms(50)                        # Pequeño delay de estabilización

    while True:
        # Botón azul (polling)
        if BTN_START.value() == 1:           # Si se presiona el botón azul
            time.sleep_ms(30)                # Debounce por software
            if BTN_START.value() == 1:       # Confirma la pulsación
                beep(60, 1000)               # Tono de confirmación
                while BTN_START.value(): time.sleep_ms(10)  # Espera a que suelte
                return "azul"                # Devuelve la opción azul
        # Botón blanco (polling O interrupción — lo que funcione primero)
        if irq_pressed or BTN_IRQ.value() == 1:  # Si hubo IRQ o polling detectó blanco
            irq_pressed = False              # Limpia la bandera
            beep(60, 1000)                   # Tono de confirmación
            time.sleep_ms(200)               # Debounce extra
            return "blanco"                  # Devuelve la opción blanco
        time.sleep_ms(20)                    # Pequeña espera entre lecturas

def mostrar_puntuacion():
    turbo_str = " [TURBO x2]" if modo_turbo else ""  # Anexa etiqueta si está en turbo
    msg = f"[SCORE] Ronda {ronda} | J1={puntaje['J1']}  J2={puntaje['J2']}{turbo_str}"  # Formatea mensaje
    print(msg)                             # Muestra el score por consola/terminal

# =========================================
# MENÚ PRINCIPAL
# =========================================
def menu_principal():
    """Muestra el menú principal y retorna la opción elegida."""
    print("\n" + "=" * 40)                 # Encabezado de consola
    print("   SISTEMA DE REFLEJOS")
    print("=" * 40)
    print("[NEGRO]   → Juego de Reflejos") # Indicación (NEGRO=AZUL en tu hardware: botón start)
    print("[ROJO 2] → Simón Dice")         # Indicación (ROJO 2=BLANCO en tu hardware: botón IRQ)
    print("=" * 40)

    opcion = esperar_boton_menu()           # Espera pulsación de AZUL o BLANCO

    if opcion == "azul":                    # Si pulsó azul
        return "reflejos"                   # Elige juego de reflejos
    else:
        return "simon"                      # Si pulsó blanco, elige Simón Dice

def menu_modo():
    """Sub-menú para elegir modo normal o rápido (turbo)."""
    print("\n" + "-" * 40)
    print("   SELECCIONA EL MODO:")
    print("-" * 40)
    print("[NEGRO]   → Modo Normal")        # Azul = modo normal
    print("[ROJO 2] → Modo Rápido (Turbo x2)") # Blanco = modo turbo
    print("-" * 40)

    opcion = esperar_boton_menu()           # Espera elección

    if opcion == "azul":
        return False                        # Devuelve False → modo normal
    else:
        return True                         # Devuelve True → modo turbo

def menu_jugadores():
    """Pide la cantidad de jugadores por consola."""
    print("\nSelecciona jugadores: 1 o 2") # Pide por consola/REPL (no por botones)
    num = int(input("> "))                  # Lee el número tecleado
    if num not in [1, 2]:                   # Si no es válido
        num = 2                             # Por defecto 2 jugadores
        print("Selección inválida → se asignan 2 jugadores por defecto")
    return num                              # Devuelve 1 o 2

# =========================================
# MODO 3: SIMÓN DICE — Funciones separadas
# (LEDs controlados por registros GPIO)
# =========================================

# Registros GPIO del ESP32
GPIO_OUT_W1TS_REG = 0x3FF44008             # Registro: escribir 1 enciende bits (GPIO 0-31)
GPIO_OUT_W1TC_REG = 0x3FF4400C             # Registro: escribir 1 apaga bits  (GPIO 0-31)
GPIO_OUT1_W1TS_REG = 0x3FF44014            # Registro: set para banco 1 (GPIO 32-39)
GPIO_OUT1_W1TC_REG = 0x3FF44018            # Registro: clear para banco 1 (GPIO 32-39)

# Tonos para cada LED
SIMON_TONOS = [262, 330, 392]              # Frecuencias musicales (Do, Mi, Sol) para cada LED
SIMON_TONO_ERROR = 150                     # Frecuencia para tono de error

def simon_led_on(idx):
    """Enciende LED por registros GPIO (solo Simón Dice)."""
    pin = LED_PINS[idx]                    # Obtiene el pin físico del LED por índice
    if pin < 32:                           # Si está en banco 0
        mem32[GPIO_OUT_W1TS_REG] = 1 << pin   # Escribe 1 en el bit del pin: set (enciende)
    else:                                  # Si está en banco 1 (>=32)
        mem32[GPIO_OUT1_W1TS_REG] = 1 << (pin - 32)  # Set en banco 1

def simon_led_off(idx):
    """Apaga LED por registros GPIO (solo Simón Dice)."""
    pin = LED_PINS[idx]
    if pin < 32:
        mem32[GPIO_OUT_W1TC_REG] = 1 << pin   # Clear bit en banco 0 (apaga)
    else:
        mem32[GPIO_OUT1_W1TC_REG] = 1 << (pin - 32)  # Clear en banco 1

def simon_all_leds_off():
    """Apaga todos los LEDs por registros (solo Simón Dice)."""
    for i in range(len(LED_PINS)):         # Recorre los 3 LEDs
        simon_led_off(i)                   # Apaga cada uno

def simon_mostrar_secuencia(secuencia):
    """Muestra la secuencia al jugador con LEDs (registros) y buzzer."""
    time.sleep_ms(500)                     # Pausa antes de empezar
    for paso in secuencia:                 # Recorre cada paso (índice de LED)
        simon_led_on(paso)                 # Enciende el LED correspondiente
        beep(400, SIMON_TONOS[paso])       # Emite tono asociado durante 400ms
        simon_led_off(paso)                # Apaga el LED
        time.sleep_ms(200)                 # Breve separación entre pasos
    time.sleep_ms(300)                     # Pausa final antes del turno del jugador

def simon_leer_jugador(secuencia):
    """Espera que el jugador repita la secuencia. Retorna: 'ok', 'fail', 'stop'."""
    estado_simon = [0, 0, 0]               # Estados anteriores para detección de flanco
    btns_simon = j1_btns[:3]               # Usa los 3 primeros botones del J1
    paso_actual = 0                        # Índice del paso que debe acertar

    while paso_actual < len(secuencia):    # Mientras falten pasos por acertar
        if BTN_STOP.value() == 1:          # Si se presiona STOP
            return "stop"                  # Sale con 'stop'

        idx = check_buttons_flanco(btns_simon, estado_simon)  # Detecta un botón presionado

        if idx is not None:                # Si hubo pulsación
            simon_led_on(idx)              # Enciende el LED correspondiente
            beep(150, SIMON_TONOS[idx])    # Tono corto para feedback
            simon_led_off(idx)             # Apaga LED

            if idx == secuencia[paso_actual]:  # Si coincide con el paso esperado
                paso_actual += 1           # Avanza al siguiente paso
            else:
                return "fail"              # Error: falla la secuencia

        time.sleep_ms(10)                  # Pequeño delay para no saturar CPU

    return "ok"                            # Si completó todos los pasos, éxito

def simon_dice():
    """Juego Simón Dice completo. Secuencias crecientes, sale al fallar o presionar STOP."""
    print("\n" + "=" * 40)
    print("   MODO SIMÓN DICE ACTIVADO")
    print("=" * 40)
    print("Repite la secuencia con los botones de J1")
    print("(Botón 1=LED1, Botón 2=LED2, Botón 3=LED3)")
    print("STOP para salir en cualquier momento")
    print("-" * 40)

    # Animación de inicio
    for _ in range(3):                     # Repite 3 veces un patrón de inicio
        for i in range(3):                 # Enciende los 3 LEDs
            simon_led_on(i)
        beep(80, 600)                      # Beep corto
        time.sleep_ms(100)
        simon_all_leds_off()               # Apaga todos
        time.sleep_ms(100)

    secuencia = []                         # Secuencia a memorizar
    simon_score = 0                        # Puntaje de rondas superadas

    while True:                            # Bucle principal del juego
        secuencia.append(random.randint(0, 2))  # Agrega un nuevo paso aleatorio (LED 0-2)
        simon_ronda = len(secuencia)       # Número de pasos a repetir (ronda actual)

        print(f"\n[SIMON] Ronda {simon_ronda} — Observa la secuencia...")
        simon_mostrar_secuencia(secuencia) # Muestra la secuencia

        print(f"[SIMON] Tu turno — Repite {simon_ronda} pasos")
        resultado = simon_leer_jugador(secuencia)  # Lee la respuesta del jugador

        if resultado == "ok":              # Si fue correcta
            simon_score += 1               # Sube el puntaje
            print(f"[SIMON] ¡Correcto! Puntuación: {simon_score}")
            beep(100, 800)                 # Doble beep de recompensa
            beep(100, 1000)
        elif resultado == "fail":          # Si falló
            print(f"\n[SIMON] ¡FALLASTE! Puntuación final: {simon_score} rondas")
            for _ in range(3):             # Patrón de error 3 veces
                for i in range(3):
                    simon_led_on(i)        # Enciende todos
                buzzer.freq(SIMON_TONO_ERROR)
                buzzer.duty(512)           # Buzzer encendido
                time.sleep_ms(200)
                simon_all_leds_off()       # Apaga LEDs
                buzzer.duty(0)             # Apaga buzzer
                time.sleep_ms(200)
            break                           # Termina el juego
        elif resultado == "stop":          # Si se presionó STOP
            print(f"\n[SIMON] Juego interrumpido. Puntuación: {simon_score} rondas")
            beep(80, 500)                  # Beep de salida
            break

    simon_all_leds_off()                   # Limpieza al salir
    buzzer.duty(0)

    print(f"[SIMON] Fin del juego.")
    print("=" * 40 + "\n")
    time.sleep(1)                          # Pausa breve antes de volver al menú

# =========================================
# JUEGO NORMAL DE REFLEJOS (Modo 1 y 2)
# (LEDs con Pin.on() / Pin.off())
# =========================================
def seleccionar_estimulo():
    """0=LED1, 1=LED2, 2=LED3, 3=BUZZER"""
    return random.randint(0, 3)            # Devuelve un objetivo aleatorio (uno de 4 estímulos)

def activar_estimulo(idx):
    if idx < 3:                            # Si el estímulo es un LED (0-2)
        leds[idx].on()                     # Enciende el LED
    else:                                  # Si el estímulo es el buzzer (3)
        buzzer.freq(1200)                  # Fija frecuencia del buzzer
        buzzer.duty(512)                   # Enciende el buzzer

def desactivar_estimulo():
    clear_outputs()                        # Apaga todos los outputs

def jugar_una_ronda(num_jugadores):
    global ronda, puntaje
    ronda += 1                             # Incrementa número de ronda

    delay = random.uniform(0.5, 2.0) if modo_turbo else random.uniform(1.0, 10.0)  # Espera aleatoria según modo
    print(f"[INFO] Esperando {delay:.1f} seg antes del estímulo...")
    time.sleep(delay)                       # Espera antes de mostrar el estímulo

    objetivo = seleccionar_estimulo()       # Selecciona qué hay que presionar
    activar_estimulo(objetivo)              # Enciende LED o buzzer objetivo
    t0 = time.ticks_ms()                    # Marca tiempo de inicio del estímulo

    ganador = None                          # Aún no hay ganador
    reacc_ms = None                         # Tiempo de reacción

    estado_j1 = [0]*len(j1_btns)            # Estados anteriores para flancos J1
    estado_j2 = [0]*len(j2_btns)            # Estados anteriores para flancos J2

    while True:                             # Bucle hasta que alguien acierte o se pare
        if BTN_STOP.value() == 1:           # Si se presiona STOP
            desactivar_estimulo()           # Apaga outputs
            return "stop", None, None       # Señala interrupción de la ronda

