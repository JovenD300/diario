import customtkinter as ctk
import sqlite3
import datetime
import random
import base64
import hashlib
import threading
import pyttsx3
from cryptography.fernet import Fernet
from tkinter import messagebox

# Configuración visual base
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class SeguridadDB:
    def __init__(self, db_name="diario_privado.db"):
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.fernet = None
        self._crear_tablas()

    def _crear_tablas(self):
        # Tabla para guardar el hash de la contraseña (simulando un login local)
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS auth (id INTEGER PRIMARY KEY, pwd_hash TEXT)''')
        # Tabla del diario (el contenido estará cifrado)
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS entradas (
                                id INTEGER PRIMARY KEY, fecha TEXT, titulo TEXT, 
                                contenido_cifrado BLOB, mood TEXT)''')
        self.conn.commit()

    def configurar_claves(self, password):
        """Deriva una clave Fernet a partir de la contraseña del usuario"""
        # Usamos SHA-256 para derivar una clave de 32 bytes y la codificamos en base64 para Fernet
        key = hashlib.sha256(password.encode()).digest()
        fernet_key = base64.urlsafe_b64encode(key)
        self.fernet = Fernet(fernet_key)

    def registrar_o_login(self, password):
        self.cursor.execute("SELECT pwd_hash FROM auth WHERE id = 1")
        resultado = self.cursor.fetchone()
        pwd_hash = hashlib.sha256(password.encode()).hexdigest()

        if resultado is None:
            # Primer uso: registrar contraseña
            self.cursor.execute("INSERT INTO auth (id, pwd_hash) VALUES (1, ?)", (pwd_hash,))
            self.conn.commit()
            self.configurar_claves(password)
            return True
        elif resultado[0] == pwd_hash:
            # Login exitoso
            self.configurar_claves(password)
            return True
        return False

    def cambiar_contrasena(self, old_password, new_password):
        # Verificar la contraseña actual y configurar la clave para descifrar los datos existentes
        if not self.registrar_o_login(old_password):
            return False

        self.cursor.execute("SELECT id, contenido_cifrado FROM entradas")
        filas = self.cursor.fetchall()
        entradas_descifradas = []
        for fila in filas:
            texto_descifrado = self.fernet.decrypt(fila[1]).decode()
            entradas_descifradas.append((fila[0], texto_descifrado))

        new_hash = hashlib.sha256(new_password.encode()).hexdigest()
        self.cursor.execute("UPDATE auth SET pwd_hash = ? WHERE id = 1", (new_hash,))
        self.configurar_claves(new_password)

        for entrada_id, texto in entradas_descifradas:
            contenido_cifrado = self.fernet.encrypt(texto.encode())
            self.cursor.execute("UPDATE entradas SET contenido_cifrado = ? WHERE id = ?", (contenido_cifrado, entrada_id))

        self.conn.commit()
        return True

    def guardar_entrada(self, titulo, contenido, mood):
        fecha = datetime.date.today().strftime("%Y-%m-%d")
        contenido_cifrado = self.fernet.encrypt(contenido.encode())
        self.cursor.execute("INSERT INTO entradas (fecha, titulo, contenido_cifrado, mood) VALUES (?, ?, ?, ?)",
                            (fecha, titulo, contenido_cifrado, mood))
        self.conn.commit()

    def obtener_entradas(self):
        self.cursor.execute("SELECT id, fecha, titulo, contenido_cifrado, mood FROM entradas ORDER BY fecha DESC")
        filas = self.cursor.fetchall()
        entradas_descifradas = []
        for fila in filas:
            try:
                texto_descifrado = self.fernet.decrypt(fila[3]).decode()
                entradas_descifradas.append((fila[0], fila[1], fila[2], texto_descifrado, fila[4]))
            except:
                pass # Ignorar si hay error de descifrado
        return entradas_descifradas

    def calcular_racha(self):
        self.cursor.execute("SELECT DISTINCT fecha FROM entradas ORDER BY fecha DESC")
        fechas = [datetime.datetime.strptime(f[0], "%Y-%m-%d").date() for f in self.cursor.fetchall()]
        if not fechas: return 0
        
        racha = 0
        fecha_actual = datetime.date.today()
        
        # Si la última entrada no es de hoy ni de ayer, la racha se rompió
        if fechas[0] != fecha_actual and fechas[0] != fecha_actual - datetime.timedelta(days=1):
            return 0

        fecha_esperada = fechas[0]
        for f in fechas:
            if f == fecha_esperada:
                racha += 1
                fecha_esperada -= datetime.timedelta(days=1)
            else:
                break
        return racha

class MotorVoz:
    def __init__(self):
        self.engine = pyttsx3.init()
        # Configurar un poco la velocidad para que suene más natural
        self.engine.setProperty('rate', 145) 

    def leer(self, texto):
        # Ejecutar en un hilo para no congelar la GUI
        def _hablar():
            self.engine.say(texto)
            self.engine.runAndWait()
        threading.Thread(target=_hablar, daemon=True).start()

class DiarioApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Diario Virtual Privado")
        self.geometry("900x600")
        self.db = SeguridadDB()
        self.voz = MotorVoz()
        
        self.mood_actual = "Normal"
        self.mood_colores = {"😎 Feliz": "#2E7D32", "😔 Triste": "#1565C0", "😡 Enojado": "#C62828", "😌 Calma": "#00838F", "Normal": "#1F6AA5"}
        
        self.prompts = [
            "¿Qué fue lo mejor que te pasó hoy?",
            "¿Hubo algún reto técnico o personal que superaste?",
            "Si el día de hoy fuera una canción, ¿cuál sería?",
            "¿Qué aprendiste hoy que no sabías ayer?",
            "Escribe sobre algo que te haya hecho reír hoy."
        ]

        self.mostrar_login()

    def mostrar_login(self):
        self.frame_login = ctk.CTkFrame(self)
        self.frame_login.pack(pady=150, padx=250, fill="both", expand=True)

        ctk.CTkLabel(self.frame_login, text="🔒 Bóveda del Diario", font=("Roboto", 24, "bold")).pack(pady=20)
        
        self.entry_pwd = ctk.CTkEntry(self.frame_login, placeholder_text="Contraseña", show="*")
        self.entry_pwd.pack(pady=10)
        
        ctk.CTkButton(self.frame_login, text="Entrar", command=self.iniciar_sesion).pack(pady=20)

    def iniciar_sesion(self):
        pwd = self.entry_pwd.get()
        if not pwd:
            messagebox.showwarning("Advertencia", "Ingresa una contraseña para continuar.")
            return
        if self.db.registrar_o_login(pwd):
            self.frame_login.destroy()
            self.mostrar_interfaz_principal()
        else:
            messagebox.showerror("Error", "Contraseña incorrecta.")

    def mostrar_interfaz_principal(self):
        # Top Bar (Racha y Prompts)
        top_frame = ctk.CTkFrame(self, height=50)
        top_frame.pack(side="top", fill="x", padx=10, pady=10)
        
        racha = self.db.calcular_racha()
        ctk.CTkLabel(top_frame, text=f"🔥 Racha: {racha} días", font=("Roboto", 16, "bold"), text_color="#FF9800").pack(side="left", padx=20)
        
        ctk.CTkButton(top_frame, text="🔑 Cambiar contraseña", fg_color="#455A64", hover_color="#37474F", command=self.mostrar_cambiar_contrasena).pack(side="right", padx=10)
        ctk.CTkButton(top_frame, text="🎲 Prompt Aleatorio", fg_color="#673AB7", hover_color="#512DA8", command=self.lanzar_prompt).pack(side="right", padx=20)

        # Main Layout
        self.frame_izquierdo = ctk.CTkScrollableFrame(self, width=250)
        self.frame_izquierdo.pack(side="left", fill="y", padx=10, pady=(0, 10))

        self.frame_derecho = ctk.CTkFrame(self)
        self.frame_derecho.pack(side="right", fill="both", expand=True, padx=(0, 10), pady=(0, 10))

        # Editor (Frame Derecho)
        self.entry_titulo = ctk.CTkEntry(self.frame_derecho, placeholder_text="Título de tu entrada...", font=("Roboto", 18))
        self.entry_titulo.pack(fill="x", padx=20, pady=10)

        # Selector de Mood
        mood_frame = ctk.CTkFrame(self.frame_derecho, fg_color="transparent")
        mood_frame.pack(fill="x", padx=20)
        ctk.CTkLabel(mood_frame, text="Estado de ánimo:").pack(side="left", padx=5)
        
        for mood in ["😎 Feliz", "😔 Triste", "😡 Enojado", "😌 Calma"]:
            ctk.CTkButton(mood_frame, text=mood, width=60, command=lambda m=mood: self.cambiar_mood(m)).pack(side="left", padx=2)

        self.textbox_contenido = ctk.CTkTextbox(self.frame_derecho, font=("Roboto", 14), wrap="word")
        self.textbox_contenido.pack(fill="both", expand=True, padx=20, pady=10)

        # Botones de Acción
        action_frame = ctk.CTkFrame(self.frame_derecho, fg_color="transparent")
        action_frame.pack(fill="x", padx=20, pady=10)
        
        self.btn_guardar = ctk.CTkButton(action_frame, text="💾 Guardar", command=self.guardar_entrada)
        self.btn_guardar.pack(side="left", padx=5)
        
        ctk.CTkButton(action_frame, text="🔊 Leer en voz alta", fg_color="#00796B", command=self.leer_texto).pack(side="right", padx=5)

        self.actualizar_lista_entradas()

    def cambiar_mood(self, mood):
        self.mood_actual = mood
        color = self.mood_colores.get(mood, "#1F6AA5")
        self.btn_guardar.configure(fg_color=color)
        self.textbox_contenido.configure(border_color=color, border_width=2)

    def lanzar_prompt(self):
        pregunta = random.choice(self.prompts)
        self.textbox_contenido.insert("end", f"\n[{pregunta}]\n- ")

    def guardar_entrada(self):
        titulo = self.entry_titulo.get()
        contenido = self.textbox_contenido.get("1.0", "end-1c")
        if not titulo or not contenido:
            messagebox.showwarning("Advertencia", "El título y el contenido no pueden estar vacíos.")
            return
            
        self.db.guardar_entrada(titulo, contenido, self.mood_actual)
        self.entry_titulo.delete(0, "end")
        self.textbox_contenido.delete("1.0", "end")
        self.cambiar_mood("Normal")
        self.actualizar_lista_entradas()
        
        # Actualizar racha visualmente (reiniciando el top frame de manera sencilla en apps reales)
        messagebox.showinfo("Éxito", "Entrada encriptada y guardada correctamente.")

    def actualizar_lista_entradas(self):
        # Limpiar lista anterior
        for widget in self.frame_izquierdo.winfo_children():
            widget.destroy()
            
        entradas = self.db.obtener_entradas()
        for entrada in entradas:
            id_ent, fecha, titulo, contenido, mood = entrada
            texto_btn = f"{fecha} - {mood}\n{titulo}"
            btn = ctk.CTkButton(self.frame_izquierdo, text=texto_btn, 
                                fg_color="transparent", border_width=1, text_color=("black", "white"),
                                command=lambda t=titulo, c=contenido, m=mood: self.cargar_entrada(t, c, m))
            btn.pack(fill="x", pady=5, padx=5)

    def cargar_entrada(self, titulo, contenido, mood):
        self.entry_titulo.delete(0, "end")
        self.entry_titulo.insert(0, titulo)
        self.textbox_contenido.delete("1.0", "end")
        self.textbox_contenido.insert("1.0", contenido)
        self.cambiar_mood(mood)

    def mostrar_cambiar_contrasena(self):
        ventana = ctk.CTkToplevel(self)
        ventana.title("Cambiar contraseña")
        ventana.geometry("380x260")
        ventana.grab_set()

        ctk.CTkLabel(ventana, text="Contraseña actual:").pack(pady=(20, 5), padx=20, anchor="w")
        entry_actual = ctk.CTkEntry(ventana, show="*")
        entry_actual.pack(padx=20, fill="x")

        ctk.CTkLabel(ventana, text="Nueva contraseña:").pack(pady=(15, 5), padx=20, anchor="w")
        entry_nueva = ctk.CTkEntry(ventana, show="*")
        entry_nueva.pack(padx=20, fill="x")

        ctk.CTkLabel(ventana, text="Confirmar nueva contraseña:").pack(pady=(15, 5), padx=20, anchor="w")
        entry_confirm = ctk.CTkEntry(ventana, show="*")
        entry_confirm.pack(padx=20, fill="x")

        def aplicar_cambio():
            actual = entry_actual.get()
            nueva = entry_nueva.get()
            confirmacion = entry_confirm.get()

            if not actual or not nueva or not confirmacion:
                messagebox.showwarning("Advertencia", "Todos los campos deben completarse.")
                return
            if nueva != confirmacion:
                messagebox.showerror("Error", "La nueva contraseña no coincide con la confirmación.")
                return
            if self.db.cambiar_contrasena(actual, nueva):
                messagebox.showinfo("Éxito", "Contraseña cambiada correctamente.")
                ventana.destroy()
            else:
                messagebox.showerror("Error", "La contraseña actual es incorrecta.")

        action_frame = ctk.CTkFrame(ventana, fg_color="transparent")
        action_frame.pack(pady=20, padx=20, fill="x")
        ctk.CTkButton(action_frame, text="Guardar", command=aplicar_cambio).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(action_frame, text="Cancelar", fg_color="#B0BEC5", hover_color="#90A4AE", command=ventana.destroy).pack(side="right", expand=True, padx=5)

    def leer_texto(self):
        texto = self.textbox_contenido.get("1.0", "end-1c")
        if texto.strip():
            self.voz.leer(texto)

if __name__ == "__main__":
    app = DiarioApp()
    app.mainloop()