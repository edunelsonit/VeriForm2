import customtkinter as ctk
import sqlite3
import csv
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageDraw, ImageTk
import io
import os
import sys
import json
import base64
import hashlib
import hmac

# ================== BRANDING ==================
COMPANY_NAME = "Nelsonict Services Limited"
TAGLINE = "Digital Exams • Data Management • IT Solutions"
CONTACT_INFO = "📞 +234 906 446 1695   |   🌐 https://nelsonict.com.ng"

# ================== DATABASE CONFIG ==================
DB_PATH = r"C:\26KG2365-X45C7-4CEF-G3FA-AWQ44R7YE325\W_A_E_C_D_a_t_a_b_a_s_e.cnt"
LICENSE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Nelsonict" / "VeriForm"
LICENSE_PATH = LICENSE_DIR / "license.json"
LICENSE_RSA_MODULUS = int.from_bytes(base64.b64decode(
    "vdXkEYwWOBmr/JUsgqf72WBRpa8eiIY1Fqoh4a6RFMXZsanSk/Z0HWqQKRcL6GPCRSztYBREtUaELh3x1sPv5S0uHsVUgYScw1pp8AjFcOMWwFq5n0mdLbWZDMgC1S9dsTs9ISF16HcaKChNOGTeZbL3z+0n0+9KDIahcbn9VrpaIywKBxP9Y68w/QS6M7TRdynF0KFGkS5cxPl4nyCSp5p09bU1kn0QkwyqX3Cc98g9NsteY8cTQcx1SUnVVVySsZtWnsGAD/dG3Ii67PQt241nVgzF+/IUP6BxAwAWa6l/FrmkxdSZBiv0/KmGJ1jnJVFaLCtcp/X2OgjDSeIpNQ=="
), "big")
LICENSE_RSA_EXPONENT = 65537
NO_REGISTRATION_MESSAGE = (
    "WAEC 2026 student data was not found on this PC. This means no students "
    "have been registered on this computer for the WAEC 2026 examination."
)

ENTRIES_TABLE = "Entries"
TEMP_TABLE = "TempEntries"

SERIAL_COL = "CandID"
NIN_COL = "NIN"
EMAIL_COL = "eMail"
PHONE_COL = "GSMNo"
DISABILITY_COL = "Disability"
CASSREF_COL = "CASSRefNo"
SURNAME_COL = "Surname"
FIRST_COL = "Firstname"
OTHER_COL = "OtherName"
DOB_COL = "DateOfBirth"
SEX_COL = "Sex"
PASSPORT_COL = "Image"  # BLOB
HIDDEN_STUDENT_COLUMNS = {
    "origin",
    "sponsortypecode",
    "userid",
    "email",
    "lgaoforigin",
    "pushedonline",
    "subject",
    "cas",
}

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")


def license_payload(system_id, device_number):
    return f"VERIFORM-LICENSE|2|{system_id}|{device_number}".encode("ascii")


def normalize_license_code(code):
    return "".join(code.split())


def validate_license_code(system_id, device_number, code):
    try:
        if not device_number.isdigit() or len(device_number) != 6:
            return False
        encoded = normalize_license_code(code)
        signature = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        number = int.from_bytes(signature, "big")
        if len(signature) != 256 or number >= LICENSE_RSA_MODULUS:
            return False
        decoded = pow(number, LICENSE_RSA_EXPONENT, LICENSE_RSA_MODULUS).to_bytes(256, "big")
        digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(
            license_payload(system_id, device_number)
        ).digest()
        expected = b"\x00\x01" + b"\xff" * (256 - len(digest_info) - 3) + b"\x00" + digest_info
        return hmac.compare_digest(decoded, expected)
    except (ValueError, TypeError):
        return False


def saved_license_is_valid():
    try:
        saved = json.loads(LICENSE_PATH.read_text(encoding="utf-8"))
        system_id = saved.get("system_id", "")
        device_number = saved.get("device_number", "")
        return bool(system_id) and validate_license_code(
            system_id, device_number, saved.get("license_code", "")
        )
    except (OSError, ValueError, AttributeError):
        return False


class LicenseActivation(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.activated = False
        self.title("VeriForm License Activation")
        self.geometry("600x520")
        self.resizable(False, False)
        ctk.CTkLabel(self, text="Activate VeriForm", font=ctk.CTkFont(size=26, weight="bold")).pack(pady=(28, 8))
        ctk.CTkLabel(self, text="Enter the System ID and matching license code provided by your administrator.", wraplength=520).pack(pady=8)
        ctk.CTkLabel(self, text="System ID").pack(pady=(12, 4))
        self.id_entry = ctk.CTkEntry(self, width=430, justify="center", placeholder_text="VF- followed by 24 letters or numbers")
        self.id_entry.pack(pady=8)
        ctk.CTkLabel(self, text="Device Number").pack(pady=(8, 4))
        self.device_number_entry = ctk.CTkEntry(
            self, width=220, justify="center", placeholder_text="Six digit number"
        )
        self.device_number_entry.pack(pady=8)
        ctk.CTkLabel(self, text="License code").pack(pady=(12, 5))
        self.code_entry = ctk.CTkTextbox(self, width=500, height=110, wrap="word")
        self.code_entry.pack(pady=5)
        ctk.CTkButton(self, text="Activate", width=220, command=self.activate).pack(pady=14)
        ctk.CTkLabel(self, text="Activation is saved in your local Windows AppData folder.", text_color="gray").pack(pady=5)

    def activate(self):
        system_id = self.id_entry.get().strip().upper()
        device_number = self.device_number_entry.get().strip()
        if len(system_id) != 27 or not system_id.startswith("VF-") or not all(
            character in "0123456789ABCDEF" for character in system_id[3:]
        ):
            messagebox.showerror("Invalid System ID", "Enter the complete System ID supplied by the administrator.", parent=self)
            return
        if len(device_number) != 6 or not device_number.isdigit():
            messagebox.showerror("Invalid Device Number", "Enter the six digit Device Number supplied by the administrator.", parent=self)
            return
        code = self.code_entry.get("1.0", "end").strip()
        if not validate_license_code(system_id, device_number, code):
            messagebox.showerror("Invalid License", "This license code does not match the System ID and Device Number.", parent=self)
            return
        try:
            LICENSE_DIR.mkdir(parents=True, exist_ok=True)
            temp_path = LICENSE_PATH.with_suffix(".tmp")
            temp_path.write_text(json.dumps({
                "system_id": system_id,
                "device_number": device_number,
                "license_code": normalize_license_code(code),
            }), encoding="utf-8")
            temp_path.replace(LICENSE_PATH)
        except OSError as exc:
            messagebox.showerror("Save Failed", f"Could not save the license:\n{exc}", parent=self)
            return
        self.activated = True
        messagebox.showinfo("Activated", "VeriForm is activated on this PC.", parent=self)
        self.destroy()

# ================== DATABASE HELPERS ==================
def db():
    return sqlite3.connect(DB_PATH)


def fetch_candidate(cassref):
    conn = db()
    cur = conn.cursor()
    cur.execute(f"""
        SELECT {SERIAL_COL},{SURNAME_COL}, {FIRST_COL}, {OTHER_COL}, {DOB_COL}, {NIN_COL},{SEX_COL}, {EMAIL_COL}, {PHONE_COL}, {DISABILITY_COL}, {PASSPORT_COL}
        FROM {ENTRIES_TABLE}
        WHERE {CASSREF_COL} = ?
    """, (cassref,))
    row = cur.fetchone()
    conn.close()
    return row


def fetch_entries(centre_code=None):
    conn = db()
    try:
        cur = conn.cursor()
        columns = cur.execute(f"PRAGMA table_info({ENTRIES_TABLE})").fetchall()
        if not columns:
            raise sqlite3.OperationalError(f"Table '{ENTRIES_TABLE}' was not found")
        query = f"SELECT * FROM {ENTRIES_TABLE}"
        parameters = ()
        if centre_code is not None:
            query += " WHERE CentreCode = ?"
            parameters = (centre_code,)
        query += " ORDER BY CentreCode, CandID"
        rows = cur.execute(query, parameters).fetchall()
        return [column[1] for column in columns], rows
    finally:
        conn.close()


def filter_entries_by_name(columns, rows, search_term):
    search_value = search_term.strip().casefold()
    if not search_value:
        return rows

    name_indexes = [
        index for index, column in enumerate(columns)
        if column.casefold() in {"surname", "firstname", "othername"}
    ]
    if not name_indexes:
        raise sqlite3.OperationalError("Name columns were not found in Entries")

    return [
        row for row in rows
        if any(
            search_value in str(row[index] or "").casefold()
            for index in name_indexes
        )
    ]


def visible_student_column_indexes(columns):
    return [
        index for index, column in enumerate(columns)
        if column.casefold() not in HIDDEN_STUDENT_COLUMNS
    ]


def fetch_schools():
    conn = db()
    try:
        cur = conn.cursor()
        return cur.execute("""
            SELECT c.CentreCode, c.Centre
            FROM Centres AS c
            INNER JOIN Entries AS e ON e.CentreCode = c.CentreCode
            GROUP BY c.CentreCode, c.Centre
            ORDER BY c.Centre COLLATE NOCASE
        """).fetchall()
    finally:
        conn.close()


def fetch_centre_codes():
    conn = db()
    try:
        cur = conn.cursor()
        rows = cur.execute("""
            SELECT DISTINCT CentreCode
            FROM Entries
            WHERE CentreCode IS NOT NULL
              AND TRIM(CAST(CentreCode AS TEXT)) <> ''
            ORDER BY CentreCode COLLATE NOCASE
        """).fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()


def fetch_school_students(centre_code):
    conn = db()
    try:
        cur = conn.cursor()
        return cur.execute("""
            SELECT e.CandID, e.CASSRefNo, e.Surname, e.FirstName, e.OtherName,
                   e.DateOfBirth, COALESCE(s.SexDesc, CAST(e.Sex AS TEXT)), e.Subject
            FROM Entries AS e
            LEFT JOIN Sex AS s ON s.SexId = e.Sex
            WHERE e.CentreCode = ?
            ORDER BY e.Surname COLLATE NOCASE, e.FirstName COLLATE NOCASE,
                     e.OtherName COLLATE NOCASE, e.CandID, e.Subject
        """, (centre_code,)).fetchall()
    finally:
        conn.close()


def fetch_centre_students(centre_code):
    conn = db()
    try:
        cur = conn.cursor()
        return cur.execute("""
            SELECT CentreCode, Surname, FirstName, OtherName,
                   DateOfBirth, NIN, GSMNo
            FROM Entries
            WHERE CentreCode = ?
            ORDER BY Surname COLLATE NOCASE, FirstName COLLATE NOCASE,
                     OtherName COLLATE NOCASE, CandID
        """, (centre_code,)).fetchall()
    finally:
        conn.close()


def export_centre_txt(centre_code, output_path):
    students = fetch_centre_students(centre_code)
    if not students:
        return 0

    with Path(output_path).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(("CentreNo", "Names", "DOB", "NIN", "Phone"))
        for centre, surname, first_name, other_name, dob, nin, phone in students:
            names = " ".join(
                str(part).strip()
                for part in (surname, first_name, other_name)
                if part is not None and str(part).strip()
            )
            writer.writerow((centre or "", names, dob or "", nin or "", phone or ""))
    return len(students)


def update_tables(cassref, surname, first, other, dob, sex):
    conn = db()
    cur = conn.cursor()

    for table in (ENTRIES_TABLE, TEMP_TABLE):
        cur.execute(f"""
            UPDATE {table}
            SET
                {SERIAL_COL} = ?,
                {SURNAME_COL} = ?,
                {FIRST_COL} = ?,
                {OTHER_COL} = ?,
                {DOB_COL} = ?,
                {NIN_COL} = ?,
                {SEX_COL} = ?,
                {EMAIL_COL} = ?,
                {PHONE_COL} = ?,
                {DISABILITY_COL} = ?
            WHERE {CASSREF_COL} = ?
        """, (surname, first, other, dob, sex, cassref))

    conn.commit()
    conn.close()


def format_entry_value(value, column=None):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return f"[BLOB: {len(value)} bytes]"
    if column is not None and column.casefold() == "sex":
        if value in (1, "1"):
            return "Male"
        if value in (2, "2"):
            return "Female"
    return str(value)


def make_passport_thumbnail(image_blob):
    image = None
    invalid_image = False
    if image_blob:
        try:
            with Image.open(io.BytesIO(image_blob)) as source:
                source.load()
                image = source.convert("RGB")
                image.thumbnail((48, 64))
        except (OSError, ValueError):
            invalid_image = True

    thumbnail = Image.new("RGB", (48, 64), "#f1f5f9")
    if image is None:
        draw = ImageDraw.Draw(thumbnail)
        draw.rectangle((0, 0, 47, 63), outline="#cbd5e1")
        draw.text(
            (3, 27),
            "Invalid" if invalid_image else "No image",
            fill="#475569",
        )
    else:
        left = (48 - image.width) // 2
        top = (64 - image.height) // 2
        thumbnail.paste(image, (left, top))
    return thumbnail, invalid_image


def export_school_pdf(centre_code, school_name, output_path):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
        )
        from xml.sax.saxutils import escape
    except ImportError as exc:
        raise RuntimeError(
            "PDF export requires ReportLab. Install it with: pip install reportlab"
        ) from exc

    students = fetch_school_students(centre_code)
    if not students:
        return 0

    page_width, _ = landscape(A4)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RosterTitle", parent=styles["Title"], alignment=TA_CENTER, fontSize=15,
    )
    cell_style = ParagraphStyle(
        "RosterCell", parent=styles["BodyText"], fontSize=7, leading=9,
    )
    header_style = ParagraphStyle(
        "RosterHeader", parent=cell_style, textColor=colors.white,
    )

    headings = (
        "Candidate ID", "CASS Reference", "Surname", "First Name", "Other Name",
        "Date of Birth", "Sex", "Subject",
    )
    table_data = [[Paragraph(escape(value), header_style) for value in headings]]
    for student in students:
        table_data.append([
            Paragraph(escape(format_entry_value(value)), cell_style)
            for value in student
        ])

    available_width = page_width - 24 * mm
    column_widths = [58, 90, 92, 82, 82, 74, 42, 105]
    scale = available_width / sum(column_widths)
    column_widths = [width * scale for width in column_widths]
    table = Table(table_data, colWidths=column_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white, colors.HexColor("#f1f5f9"),
        ]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    document = SimpleDocTemplate(
        str(output_path), pagesize=landscape(A4),
        rightMargin=12 * mm, leftMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title=f"Student Roster - {school_name}",
    )
    document.build([
        Paragraph(f"Student Roster - {escape(school_name)}", title_style),
        Spacer(1, 5 * mm),
        table,
    ])
    return len(students)


# ================== UI ==================
class CandidatePassportEditor(ctk.CTkToplevel):

    def __init__(self, parent):
        super().__init__(parent)
        self.parent_window = parent
        self.title("Verixam - Candidate Biodata Editor")
        self.geometry("600x600")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.return_to_parent)

        # -------- HEADER --------
        header = ctk.CTkFrame(self, corner_radius=12)
        header.pack(fill="x", padx=20, pady=(15, 8))

        ctk.CTkLabel(header, text=COMPANY_NAME,
                     font=ctk.CTkFont(size=24, weight="bold")).pack(pady=(10, 0))
        ctk.CTkLabel(header, text=TAGLINE, text_color="gray").pack(pady=(0, 10))

        # -------- MAIN FRAME --------
        frame = ctk.CTkScrollableFrame(self, corner_radius=12)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        ctk.CTkLabel(frame, text="Edit Candidate Biodata", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        # CASS REF
        self.ref_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Enter CASSRefNo")
        self.ref_entry.pack(pady=5)
        ctk.CTkButton(frame, text="Load Candidate", command=self.load_candidate).pack(pady=10)

        # Form
        self.serial_label = ctk.CTkLabel(frame, text="Candidate ID", font=ctk.CTkFont(size=12, weight="bold"))
        self.serial_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Candidate ID")
        self.surname_label = ctk.CTkLabel(frame, text="Surname", font=ctk.CTkFont(size=12, weight="bold"))
        self.surname_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Surname/Last Name")
        self.first_name_label = ctk.CTkLabel(frame, text="Firstname", font=ctk.CTkFont(size=12, weight="bold")) 
        self.firstname_entry = ctk.CTkEntry(frame, width=280, placeholder_text="First Name")
        self.other_name_label = ctk.CTkLabel(frame, text="Other Name", font=ctk.CTkFont(size=12, weight="bold"))
        self.othername_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Other Name")
        self.dob_label = ctk.CTkLabel(frame, text="Date of Birth", font=ctk.CTkFont(size=12, weight="bold"))
        self.dob_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Date of Birth (YYYY-MM-DD)")
        self.sex_combo_label = ctk.CTkLabel(frame, text="Sex", font=ctk.CTkFont(size=12, weight="bold"))
        self.sex_combo = ctk.CTkComboBox(frame, values=["Male", "Female"], width=280)
        self.nin_label = ctk.CTkLabel(frame, text="NIN", font=ctk.CTkFont(size=12, weight="bold"))
        self.nin_entry = ctk.CTkEntry(frame, width=280, placeholder_text="National Identification Number")
        self.email_label = ctk.CTkLabel(frame, text="Email", font=ctk.CTkFont(size=12, weight="bold"))
        self.email_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Email Address")
        self.phone_label = ctk.CTkLabel(frame, text="Phone Number", font=ctk.CTkFont(size=12, weight="bold"))
        self.phone_entry = ctk.CTkEntry(frame, width=280, placeholder_text="Phone Number")
        self.disability_label = ctk.CTkLabel(frame, text="Disability", font=ctk.CTkFont(size=12, weight="bold"))
        self.disability_combo = ctk.CTkComboBox(frame, values=["None", "Visually impaired", "Hearing/Speech impaired", "Mentally impaired", "Physically impaired(Lame/Cripple)", "Spastic/Palsy/Epileptic conditions", "Albino"], width=280)

        for w in (self.serial_label, self.serial_entry, self.surname_label, self.surname_entry, self.first_name_label, self.firstname_entry, self.other_name_label, self.othername_entry, self.dob_label, self.dob_entry, self.sex_combo_label, self.sex_combo, self.nin_label, self.nin_entry, self.email_label, self.email_entry, self.phone_label, self.phone_entry, self.disability_label, self.disability_combo):
            w.pack(pady=5)

        # Passport Display
        self.passport_label = ctk.CTkLabel(frame, text="Passport Preview Not Loaded")
        self.passport_label.pack(pady=15)

        # Update Button
        ctk.CTkButton(
            frame, text="Update Candidate Biodata", width=300,
            fg_color="#2563eb", command=self.update_candidate
        ).pack(pady=15)
        ctk.CTkButton(
            frame, text="View All Entries / Export School PDF", width=300,
            command=self.open_entries_viewer
        ).pack(pady=(0, 15))
        ctk.CTkButton(
            frame, text="Back to Main Menu", width=300,
            command=self.return_to_parent
        ).pack(pady=(0, 15))

        # Footer
        footer = ctk.CTkFrame(self, corner_radius=10)
        footer.pack(fill="x", padx=20, pady=(8, 15))
        ctk.CTkLabel(footer, text=CONTACT_INFO, font=ctk.CTkFont(size=11), text_color="gray").pack(pady=8)

    def open_entries_viewer(self):
        if hasattr(self, "entries_window") and self.entries_window.winfo_exists():
            self.entries_window.deiconify()
            self.entries_window.lift()
            self.entries_window.focus()
            self.withdraw()
            return
        self.entries_window = EntriesViewer(self)
        self.withdraw()

    def return_to_parent(self):
        self.destroy()
        if self.parent_window.winfo_exists():
            self.parent_window.deiconify()
            self.parent_window.lift()
            self.parent_window.focus_force()

    # ================== LOGIC ==================
    def load_candidate(self):
        cassref = self.ref_entry.get().strip()
        if not cassref:
            messagebox.showerror("Error", "CASSRefNo is required")
            return

        data = fetch_candidate(cassref)
        if not data:
            messagebox.showerror("Not Found", "Candidate not found")
            return

        surname, firstname, othername, dob, sex, passport_blob = data

        # Pre-fill form
        self.surname_entry.delete(0, "end")
        self.surname_entry.insert(0, surname or "")

        self.firstname_entry.delete(0, "end")
        self.firstname_entry.insert(0, firstname or "")

        self.othername_entry.delete(0, "end")
        self.othername_entry.insert(0, othername or "")
        
        self.dob_entry.delete(0, "end")
        self.dob_entry.insert(0, dob or "")

        self.sex_combo.set("Male" if sex == 1 else "Female")
        self.disability_combo.set("None" if Disability==1 else "Visually impaired" if Disability==2 else "Hearing/Speech impaired" if Disability==3 else "Mentally impaired" if Disability==4 else "Physically impaired(Lame/Cripple)" if Disability==5 else "Spastic/Palsy/Epileptic conditions" if Disability==6 else "Albino" if Disability==7 else "None")

        # Display passport
        if passport_blob:
            try:
                image = Image.open(io.BytesIO(passport_blob))
                image = image.resize((120, 140))  # Resize to fit label
                self.photo = ImageTk.PhotoImage(image)
                self.passport_label.configure(image=self.photo, text="")
            except Exception as e:
                self.passport_label.configure(text="Unable to display passport", image="")
        else:
            self.passport_label.configure(text="No passport found", image="")

    def update_candidate(self):
        cassref = self.ref_entry.get().strip()
        surname = self.surname_entry.get().strip().capitalize()
        firstname = self.firstname_entry.get().strip().capitalize()
        othername = self.othername_entry.get().strip().capitalize()
        dob = self.dob_entry.get().strip()
        if dob and not self._is_valid_date(dob):
            messagebox.showerror("Error", "Date must be in YYYY-MM-DD format")
            return
        sex_text = self.sex_combo.get().strip()
        sex = 1 if sex_text == "Male" else 2

        if not (cassref and surname and firstname and dob and sex_text):
            messagebox.showerror("Error", "Required fields missing")
            return

        if not messagebox.askyesno(
            "Confirm Update",
            "This will update BOTH Cass and Captured Data.\nProceed?"
        ):
            return

        update_tables(cassref, surname, firstname, othername, dob, sex)
        messagebox.showinfo("Success", "Candidate biodata updated successfully")


class EntriesViewer(ctk.CTkToplevel):

    def __init__(self, parent, initial_centre_code=None):
        super().__init__(parent)
        self.parent_window = parent
        self.title("Entries - All Records")
        self.geometry("1320x760")
        self.minsize(900, 500)
        self.protocol("WM_DELETE_WINDOW", self.return_to_parent)

        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(
            "Veriform.Treeview",
            background="#ffffff",
            fieldbackground="#ffffff",
            foreground="#1e293b",
            rowheight=72,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Veriform.Treeview.Heading",
            background="#e2e8f0",
            foreground="#0f172a",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
        )
        style.map(
            "Veriform.Treeview",
            background=[("selected", "#2563eb")],
            foreground=[("selected", "#ffffff")],
        )

        toolbar = ctk.CTkFrame(self)
        toolbar.pack(fill="x", padx=12, pady=12)

        ctk.CTkLabel(
            toolbar, text="Student List", font=ctk.CTkFont(size=18, weight="bold")
        ).pack(side="left", padx=10, pady=8)
        ctk.CTkButton(
            toolbar, text="Back", width=80, command=self.return_to_parent
        ).pack(side="left", padx=(4, 10), pady=8)
        self.records_label = ctk.CTkLabel(toolbar, text="")
        self.records_label.pack(side="left", padx=10)
        ctk.CTkButton(
            toolbar, text="Refresh", command=self.refresh_current_entries
        ).pack(side="right", padx=8, pady=8)

        ctk.CTkButton(
            toolbar, text="Run Task", command=self.run_selected_task
        ).pack(side="right", padx=8, pady=8)
        self.task_combo = ctk.CTkOptionMenu(
            toolbar,
            values=[
                "View All Entries",
                "View Students by CentreNo",
                "Export Centre TXT",
                "Export School PDF",
            ],
            width=220,
        )
        self.task_combo.set("View All Entries")
        self.task_combo.pack(side="right", padx=4, pady=8)
        ctk.CTkLabel(toolbar, text="Task:").pack(side="right", padx=(8, 2))

        ctk.CTkLabel(toolbar, text="CentreNo:").pack(side="right", padx=(8, 2))
        self.centre_combo = ttk.Combobox(toolbar, state="readonly", width=34)
        self.centre_combo.pack(side="right", padx=4, pady=8)

        search_bar = ctk.CTkFrame(self)
        search_bar.pack(fill="x", padx=12, pady=(0, 8))
        ctk.CTkLabel(search_bar, text="Search names:").pack(
            side="left", padx=(10, 4), pady=8
        )
        self.name_search_entry = ctk.CTkEntry(
            search_bar,
            placeholder_text="Surname, first name, or other name",
        )
        self.name_search_entry.pack(
            side="left", fill="x", expand=True, padx=4, pady=8
        )
        self.name_search_entry.bind("<Return>", self.search_students)
        ctk.CTkButton(
            search_bar, text="Search", width=90, command=self.search_students
        ).pack(side="left", padx=(4, 2), pady=8)
        ctk.CTkButton(
            search_bar, text="Clear", width=80, command=self.clear_name_search
        ).pack(side="left", padx=(2, 8), pady=8)

        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.tree = ttk.Treeview(
            table_frame,
            show="tree headings",
            selectmode="browse",
            style="Veriform.Treeview",
        )
        self.tree.tag_configure("evenrow", background="#ffffff")
        self.tree.tag_configure("oddrow", background="#f1f5f9")
        vertical_scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.tree.yview
        )
        horizontal_scrollbar = ttk.Scrollbar(
            table_frame, orient="horizontal", command=self.tree.xview
        )
        self.tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        self.current_centre_code = None
        self.load_schools()
        if initial_centre_code is None:
            self.refresh_entries()
        else:
            centre_index = next(
                (
                    index for index, (code, _) in enumerate(self.schools)
                    if code == initial_centre_code
                ),
                None,
            )
            if centre_index is None:
                messagebox.showerror(
                    "CentreNo Not Found",
                    f"No Entries were found for CentreNo {initial_centre_code}.",
                    parent=self,
                )
                self.return_to_parent()
                return
            self.centre_combo.current(centre_index)
            self.task_combo.set("View Students by CentreNo")
            self.refresh_entries(initial_centre_code)

    def return_to_parent(self):
        self.destroy()
        if self.parent_window.winfo_exists():
            self.parent_window.deiconify()
            self.parent_window.lift()
            self.parent_window.focus_force()

    def load_schools(self):
        try:
            self.schools = fetch_schools()
        except sqlite3.Error as exc:
            messagebox.showerror("Database Error", f"Could not load schools:\n{exc}", parent=self)
            self.schools = []
            return

        self.centre_labels = [
            f"{code} - {name}" for code, name in self.schools
        ]
        self.centre_combo.configure(values=self.centre_labels)
        if self.centre_labels:
            self.centre_combo.current(0)

    def selected_centre(self):
        selection = self.centre_combo.current()
        if selection < 0 or selection >= len(self.schools):
            return None
        return self.schools[selection]

    def run_selected_task(self):
        task = self.task_combo.get()
        if task == "View All Entries":
            self.name_search_entry.delete(0, "end")
            self.refresh_entries()
        elif task == "View Students by CentreNo":
            centre = self.selected_centre()
            if centre is None:
                messagebox.showwarning(
                    "Select a CentreNo", "Choose a CentreNo first.", parent=self
                )
                return
            self.name_search_entry.delete(0, "end")
            self.refresh_entries(centre[0])
        elif task == "Export Centre TXT":
            self.save_centre_txt()
        elif task == "Export School PDF":
            self.save_school_pdf()

    def refresh_current_entries(self):
        self.refresh_entries(
            self.current_centre_code, self.name_search_entry.get()
        )

    def search_students(self, event=None):
        self.refresh_current_entries()

    def clear_name_search(self):
        self.name_search_entry.delete(0, "end")
        self.refresh_entries(self.current_centre_code)

    def refresh_entries(self, centre_code=None, search_name=""):
        try:
            columns, rows = fetch_entries(centre_code)
            rows = filter_entries_by_name(columns, rows, search_name)
        except sqlite3.Error as exc:
            messagebox.showerror("Database Error", f"Could not load Entries:\n{exc}", parent=self)
            return

        self.current_centre_code = centre_code
        self.tree.delete(*self.tree.get_children())
        record_summary = f"{len(rows)} students"
        if centre_code is not None:
            record_summary += f" - CentreNo {centre_code}"
        if search_name.strip():
            record_summary += f" matching '{search_name.strip()}'"
        self.records_label.configure(text=record_summary)
        visible_indexes = visible_student_column_indexes(columns)
        visible_columns = [columns[index] for index in visible_indexes]
        self.tree.configure(columns=visible_columns)
        self.tree.heading("#0", text="Passport", anchor="center")
        self.tree.column(
            "#0", width=82, minwidth=82, stretch=False, anchor="center"
        )
        column_widths = {
            "CentreCode": 110,
            "CandID": 115,
            "CASSRefNo": 155,
            "NIN": 140,
            "Surname": 150,
            "FirstName": 150,
            "OtherName": 150,
            "DateOfBirth": 120,
            "Sex": 75,
            "Disability": 140,
            "UseBraille": 100,
            "Image": 135,
            "GSMNo": 135,
            "DateRegistered": 170,
            "DateLastAmmended": 180,
            "DatePushedOnline": 170,
        }
        for column in visible_columns:
            width = column_widths.get(column, 145)
            self.tree.heading(column, text=column, anchor="w")
            self.tree.column(
                column, width=width, minwidth=min(width, 90),
                stretch=False, anchor="w",
            )
        image_index = next(
            (
                index for index, column in enumerate(columns)
                if column.casefold() == "image"
            ),
            None,
        )
        self.passport_images = []
        invalid_image_count = 0
        for index, row in enumerate(rows):
            passport_photo = None
            if image_index is not None:
                thumbnail, invalid_image = make_passport_thumbnail(row[image_index])
                invalid_image_count += invalid_image
                passport_photo = ImageTk.PhotoImage(thumbnail, master=self.tree)
                self.passport_images.append(passport_photo)
            self.tree.insert(
                "",
                "end",
                values=tuple(
                    format_entry_value(row[column_index], columns[column_index])
                    for column_index in visible_indexes
                ),
                image=passport_photo,
                tags=("evenrow" if index % 2 == 0 else "oddrow",),
            )
        if invalid_image_count:
            messagebox.showwarning(
                "Passport Preview",
                f"{invalid_image_count} passport images could not be decoded "
                "and are marked Invalid.",
                parent=self,
            )

    def save_centre_txt(self):
        centre = self.selected_centre()
        if centre is None:
            messagebox.showwarning(
                "Select a CentreNo", "Choose a CentreNo before exporting.", parent=self
            )
            return

        centre_code, _ = centre
        desktop = Path.home() / "Desktop"
        initial_directory = desktop if desktop.is_dir() else Path.home()
        output_path = filedialog.asksaveasfilename(
            parent=self,
            title="Export Centre Students to TXT",
            initialdir=str(initial_directory),
            initialfile=f"Students_{centre_code}.txt",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt")],
        )
        if not output_path:
            return

        try:
            student_count = export_centre_txt(centre_code, output_path)
        except (OSError, sqlite3.Error) as exc:
            messagebox.showerror("TXT Export Failed", str(exc), parent=self)
            return

        if student_count == 0:
            messagebox.showwarning(
                "No Students",
                f"No Entries were found for CentreNo {centre_code}.",
                parent=self,
            )
            return
        messagebox.showinfo(
            "TXT Exported",
            f"Exported {student_count} students to:\n{output_path}",
            parent=self,
        )

    def save_school_pdf(self):
        centre = self.selected_centre()
        if centre is None:
            messagebox.showwarning(
                "Select a CentreNo", "Choose a CentreNo before exporting.", parent=self
            )
            return

        centre_code, school_name = centre
        desktop = Path.home() / "Desktop"
        initial_directory = desktop if desktop.is_dir() else Path.home()
        safe_school_name = "".join(
            "_" if character in '<>:"/\\|?*' else character
            for character in school_name
        ).strip(" .") or "School"
        output_path = filedialog.asksaveasfilename(
            parent=self,
            title="Save School Student Roster",
            initialdir=str(initial_directory),
            initialfile=f"{safe_school_name} - student roster.pdf",
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not output_path:
            return

        try:
            student_count = export_school_pdf(centre_code, school_name, output_path)
        except (OSError, sqlite3.Error, RuntimeError) as exc:
            messagebox.showerror("PDF Export Failed", str(exc), parent=self)
            return

        if student_count == 0:
            messagebox.showwarning(
                "No Students", f"No Entries were found for {school_name}.", parent=self
            )
            return
        messagebox.showinfo(
            "PDF Exported",
            f"Exported {student_count} student entries to:\n{output_path}",
            parent=self,
        )


class StandardEntryMenu(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("Veriform - Standard Entry")
        self.geometry("620x520")
        self.resizable(False, False)

        header = ctk.CTkFrame(self, corner_radius=12)
        header.pack(fill="x", padx=24, pady=(24, 16))
        ctk.CTkLabel(
            header,
            text="Standard Entry",
            font=ctk.CTkFont(size=26, weight="bold"),
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            header, text="Choose a task to continue", text_color="gray",
        ).pack(pady=(0, 18))

        tasks = ctk.CTkFrame(self, corner_radius=12)
        tasks.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        ctk.CTkButton(
            tasks,
            text="Update Student Data",
            width=340,
            height=48,
            command=self.open_candidate_editor,
        ).pack(pady=(28, 20))
        ctk.CTkLabel(
            tasks,
            text="View School Candidates",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(4, 6))
        ctk.CTkLabel(
            tasks,
            text="Enter the CentreNo to filter candidates from Entries.",
            text_color="gray",
        ).pack(pady=(0, 8))

        self.centre_entry = ctk.CTkEntry(
            tasks, width=340, placeholder_text="Enter CentreNo"
        )
        self.centre_entry.pack(pady=6)
        ctk.CTkButton(
            tasks,
            text="Choose CentreNo from Entries",
            width=340,
            command=self.choose_centre_code,
        ).pack(pady=(6, 2))
        ctk.CTkButton(
            tasks,
            text="View Candidates",
            width=340,
            height=44,
            command=self.view_school_candidates,
        ).pack(pady=(8, 24))

        footer = ctk.CTkFrame(self, corner_radius=10)
        footer.pack(fill="x", padx=24, pady=(0, 20))
        ctk.CTkLabel(
            footer,
            text=CONTACT_INFO,
            font=ctk.CTkFont(size=11),
            text_color="gray",
        ).pack(pady=8)

    def open_candidate_editor(self):
        if hasattr(self, "candidate_editor") and self.candidate_editor.winfo_exists():
            self.candidate_editor.deiconify()
            self.candidate_editor.lift()
            self.candidate_editor.focus_force()
        else:
            self.candidate_editor = CandidatePassportEditor(self)
        self.withdraw()

    def choose_centre_code(self):
        try:
            centre_codes = fetch_centre_codes()
        except sqlite3.Error as exc:
            messagebox.showerror(
                "Database Error", f"Could not load CentreNo values:\n{exc}", parent=self
            )
            return

        if not centre_codes:
            messagebox.showwarning(
                "No CentreNo Values",
                "No CentreCode values were found in Entries.",
                parent=self,
            )
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("Choose CentreNo")
        dialog.geometry("440x220")
        dialog.resizable(False, False)
        dialog.transient(self)
        ctk.CTkLabel(
            dialog,
            text="Select a CentreNo from Entries",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(padx=20, pady=(24, 12))

        centre_selector = ttk.Combobox(
            dialog, values=centre_codes, state="readonly", width=34
        )
        centre_selector.pack(padx=20, pady=8)
        centre_selector.current(0)

        def use_selected_centre():
            centre_code = centre_selector.get()
            if not centre_code:
                messagebox.showwarning(
                    "Select a CentreNo", "Choose a CentreNo first.", parent=dialog
                )
                return
            self.centre_entry.delete(0, "end")
            self.centre_entry.insert(0, centre_code)
            dialog.destroy()

        ctk.CTkButton(
            dialog, text="Use CentreNo", command=use_selected_centre
        ).pack(padx=20, pady=(12, 20))
        dialog.grab_set()

    def view_school_candidates(self):
        centre_code = self.centre_entry.get().strip()
        if not centre_code:
            messagebox.showerror(
                "CentreNo Required",
                "Enter a CentreNo to view school candidates.",
                parent=self,
            )
            return

        try:
            _, rows = fetch_entries(centre_code)
        except sqlite3.Error as exc:
            messagebox.showerror(
                "Database Error", f"Could not load Entries:\n{exc}", parent=self
            )
            return

        if not rows:
            messagebox.showwarning(
                "CentreNo Not Found",
                f"No candidates were found for CentreNo {centre_code}.",
                parent=self,
            )
            return

        self.entries_window = EntriesViewer(self, initial_centre_code=centre_code)
        if self.entries_window.winfo_exists():
            self.withdraw()


# ================== RUN ==================
if __name__ == "__main__":
    if not saved_license_is_valid():
        activation = LicenseActivation()
        activation.mainloop()
        if not activation.activated:
            raise SystemExit(0)

    if not Path(DB_PATH).is_file():
        messagebox.showinfo(
            "WAEC 2026 Registration Not Found",
            NO_REGISTRATION_MESSAGE,
        )
        raise SystemExit(0)

    app = StandardEntryMenu()
    app.mainloop()
