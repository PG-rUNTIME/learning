import json,re,os
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XImg
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment
from PIL import Image
OUT='out'
qs=json.load(open(f'{OUT}/questions.json'))
def topic(q):
    t=q['question'].lower(); o=' '.join(q['options']).lower()
    if re.search(r'\bcar [abc]\b',o) or 'right of way' in t or 'goes first' in t or 'goes last' in t: return 'right_of_way'
    if re.search(r'sign|signal|robot|traffic light|marking|line',t): return 'signs_signals_markings'
    if re.search(r'speed|km/h',t+o): return 'speed_limits'
    if re.search(r'motor ?cycl|heavy vehicle|trailer|tow|bus',t): return 'vehicle_types'
    return 'general_rules'
L='ABCD'
final=[]
for q in qs:
    final.append({"id":q['id'],"test_number":q['test_number'],"topic":topic(q),"question":q['question'],
      "image":q['image'],"options":q['options'],"answer_index":q['answer_index'],
      "answer_letter":L[q['answer_index']] if q['answer_index'] is not None else None,
      "answer":q['answer'],"source":{"file":"VID.pdf","pages":q['source_pages'],
      "bold_answer_index":q['bold_answer_index']},"needs_review":bool(q['flags']),"review_notes":q['flags']})
json.dump(final,open(f'{OUT}/questions.json','w'),indent=2,ensure_ascii=False)

wb=Workbook(); ws=wb.active; ws.title='Questions'
F=Font(name='Arial',size=10); FB=Font(name='Arial',size=10,bold=True,color='FFFFFF')
hdr=['ID','Test','Topic (auto)','Picture','Question','Option A','Option B','Option C','Option D','Correct letter','Correct answer','Problems found','Your check','Notes / fix']
ws.append(hdr)
for c in ws[1]: c.font=FB; c.fill=PatternFill('solid',fgColor='1F4E78'); c.alignment=Alignment(wrap_text=True,vertical='center')
os.makedirs('thumbs',exist_ok=True)
yellow=PatternFill('solid',fgColor='FFF2CC'); red=PatternFill('solid',fgColor='F8CBAD'); green=PatternFill('solid',fgColor='E2EFDA')
for i,q in enumerate(final,start=2):
    opts=q['options']+['']*(4-len(q['options']))
    ws.append([q['id'],q['test_number'],q['topic'],'',q['question'],*opts[:4],q['answer_letter'] or '',q['answer'] or '','; '.join(q['review_notes']),'',''])
    for c in ws[i]: c.font=F; c.alignment=Alignment(wrap_text=True,vertical='top')
    if q['answer_index'] is not None: ws.cell(i,6+q['answer_index']).fill=green
    if q['review_notes']: ws.cell(i,12).fill=red
    ws.cell(i,13).fill=yellow; ws.cell(i,14).fill=yellow
    if q['image']:
        im=Image.open(f'{OUT}/{q["image"]}').convert('RGB'); im.thumbnail((90,90))
        p=f'thumbs/{q["id"]}.png'; im.save(p)
        xi=XImg(p); ws.add_image(xi,f'D{i}'); ws.row_dimensions[i].height=72
    else: ws.row_dimensions[i].height=45
for col,w in zip('ABCDEFGHIJKLMN',[7,6,16,14,40,24,24,24,18,9,30,30,12,30]): ws.column_dimensions[col].width=w
ws.freeze_panes='E2'; ws.auto_filter.ref=f'A1:N{len(final)+1}'
dv=DataValidation(type='list',formula1='"OK,Fix needed,Remove"',allow_blank=True); ws.add_data_validation(dv); dv.add(f'M2:M{len(final)+1}')
n=len(final)+1
s=wb.create_sheet('Summary',0)
rows=[('How to use this sheet',None),
 ('1. Go to the Questions tab. The correct option is shaded green.',None),
 ('2. Compare each row with the picture and VID.pdf, then pick OK, Fix needed or Remove in the yellow "Your check" column.',None),
 ('3. Start with rows that have a red "Problems found" cell (filter that column).',None),
 ('4. Write the correction in "Notes / fix" (e.g. "Correct answer is B").',None),
 ('',None),('Progress',None),
 ('Total questions',f'=COUNTA(Questions!A2:A{n})'),
 ('Questions with a picture',f'=COUNTIF(Questions!K2:K{n},"<>")-COUNTIF(Questions!K2:K{n},"<>")+SUMPRODUCT(--(Questions!E2:E{n}<>""))-{sum(1 for q in final if not q["image"])}'),
 ('Flagged by extraction',f'=COUNTIF(Questions!L2:L{n},"?*")'),
 ('Checked: OK',f'=COUNTIF(Questions!M2:M{n},"OK")'),
 ('Checked: Fix needed',f'=COUNTIF(Questions!M2:M{n},"Fix needed")'),
 ('Checked: Remove',f'=COUNTIF(Questions!M2:M{n},"Remove")'),
 ('Not yet checked',f'=B8-B11-B12-B13'),
 ('% checked',f'=IF(B8=0,0,(B11+B12+B13)/B8)')]
for r in rows: s.append(list(r))
for row in s.iter_rows():
    for c in row: c.font=F
s['A1'].font=Font(name='Arial',size=14,bold=True); s['A7'].font=Font(name='Arial',size=11,bold=True)
s['B15'].number_format='0%'; s.column_dimensions['A'].width=100; s.column_dimensions['B'].width=12
# simpler pictures count: replace convoluted formula with hardcoded count + note
s['B9']=sum(1 for q in final if q['image']); s['B9'].font=Font(name='Arial',size=10,color='0000FF')
s['B9'].comment=Comment('Counted from the extracted images (pictures are not cell values, so no formula can count them).','Claude')
wb.save(f'{OUT}/VID_questions_review.xlsx')
print('ok')
