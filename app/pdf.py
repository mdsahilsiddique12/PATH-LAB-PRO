from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import black, red

from .utils import is_abnormal

PAGE_W, PAGE_H = A4


class PdfRenderer:
    def __init__(self, path, use_color=True):
        self.path = path
        self.c = canvas.Canvas(path, pagesize=A4)
        self.c.setTitle("Lab Report")
        self.font = "Helvetica"
        self.font_bold = "Helvetica-Bold"
        self.use_color = use_color

    def draw_header(self, patient):
        c = self.c
        c.setFont(self.font, 11)
        x_left = 40
        x_right = 300
        y = PAGE_H - 60
        line_h = 16

        c.drawString(x_left, y, f"NAME: {patient['name']}")
        c.drawString(x_right, y, f"AGE/gender: {patient['age_gender']}")
        y -= line_h
        c.drawString(x_left, y, f"REFERRED BY: {patient['referred_by']}")
        c.drawString(x_right, y, f"COLLECTION DATE: {patient['collection_date']}")
        y -= line_h
        c.drawString(x_left, y, f"LAB NO.- {patient['lab_number']}")
        c.drawString(x_right, y, f"REPORTING DATE: {patient['reporting_date']}")
        y -= line_h * 1.5
        return y

    def draw_report(self, patient, test_def, values):
        c = self.c
        y = self.draw_header(patient)

        c.setFont(self.font_bold, 12)
        c.drawString(40, y, test_def.header)
        y -= 18

        c.setFont(self.font_bold, 11)
        c.drawString(40, y, test_def.investigation_line)
        y -= 16

        label_x = 50
        value_x = 260
        ref_x = 400
        line_h = 14

        for section in test_def.sections:
            if section.title:
                c.setFont(self.font_bold, 11)
                c.drawString(label_x, y, section.title)
                y -= line_h
            for label, key, ref in section.rows:
                if label and not key and not ref:
                    c.setFont(self.font, 10.5)
                    c.drawString(label_x, y, label)
                    y -= line_h
                    continue
                c.setFont(self.font, 10.5)
                c.drawString(label_x, y, label)
                val = values.get(key, "") if key else ""
                if key:
                    abnormal = is_abnormal(val, ref)
                    if self.use_color:
                        c.setFillColor(red if abnormal else black)
                    c.drawString(value_x, y, str(val))
                    c.setFillColor(black)
                if ref:
                    c.setFont(self.font, 9.5)
                    c.drawString(ref_x, y, ref)
                    c.setFont(self.font, 10.5)
                y -= line_h
            for line in section.extra_lines:
                c.setFont(self.font, 9.5)
                c.drawString(label_x, y, line)
                y -= line_h
            y -= line_h * 0.5

        c.setFont(self.font_bold, 10.5)
        c.drawString(40, y, "COMMENTS: ***")
        y -= line_h
        c.setFont(self.font, 10)
        c.drawString(40, y, "PLEASE CORRELATE WITH CLINICAL CONDITIONS")
        y -= line_h * 1.2
        c.setFont(self.font_bold, 10.5)
        c.drawString(40, y, "THANKS FOR REFERRAL")

        c.showPage()

    def save(self):
        self.c.save()
