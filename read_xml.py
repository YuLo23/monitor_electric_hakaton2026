import re
import time
import os
from collections import deque
from io import BytesIO
from itertools import islice

from mimesis import Generic
from mimesis.locales import Locale
from wordfreq import zipf_frequency
from lxml import etree

def transliterate_word(word: str) -> str:
    TRANSLIT_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    
    result = []
    for char in word:
        lower_char = char.lower()
        if lower_char in TRANSLIT_MAP:
            mapped = TRANSLIT_MAP[lower_char]
            result.append(mapped.capitalize() if char.isupper() else mapped)
        else:
            result.append(char)
    return "".join(result)

def update_dict(shared_dict: dict, key: str, value: str):
    shared_dict[key] = value

def read_dict(shared_dict: dict, key: str):
    return shared_dict.get(key)

def generate_person_name() -> str:
    return transliterate_word(f'{mimesis_g_ru.person.surname()} {mimesis_g_ru.person.name()} {mimesis_g_ru.person.name()}')

def generate_company_name() -> str:
    return transliterate_word(f'{mimesis_g_en.finance.company_type(abbr=True)} {mimesis_g_en.food.fruit()}')

def generate_street() -> str:
    return transliterate_word(f'{mimesis_g_ru.address.street_name()} Street')

def generate_country() -> str:
    return transliterate_word(f'{mimesis_g_ru.address.country()}')

def generate_city() -> str:
    return transliterate_word(f'{mimesis_g_ru.address.city()}')

def generate_province() -> str:
    return transliterate_word(f'{mimesis_g_ru.address.province()}')

def generate_energoobject_name() -> str:
    return transliterate_word(f'{mimesis_g_ru.random.choice((mimesis_g_ru.food.fruit(), mimesis_g_ru.food.vegetable()))}\'naya')

def is_common_english_word(word: str) -> bool:
    freq = zipf_frequency(word.lower(), 'en')
    # Если слово написано с заглавной буквы (как Black, Sea, Rostov), 
    # отсекаем только сверхчастые служебные слова (The, Of, In, To, At, On, For - freq > 5.5).
    # А все технические слова с заглавной буквы (Power, Transformer, Office) отсечёт CIM_STOP_WORDS.
    if word[0].isupper():
        return freq > 3.8
    return freq > 2.5

def is_common_russian_word(word: str) -> bool:
    # Обычные английские слова (Emergency=4.9, Limit=4.6, Connector=3.1, Installation=4.3) имеют оценку > 2.5.
    # Уникальные названия (Kadiana, Sanankoro, Kofoulate) имеют оценку 0.0.
    return zipf_frequency(word.lower(), 'ru') > 2.5

def extract_names_from_cim(raw_text: str) -> list[str]:
    # Шаг 1: Удаляем классы напряжения и электрические величины (35 kV, 0.4kV, 10 MVA) ДО замены точек!
    text = re.sub(
        r'(?<![a-zа-яё0-9])\d+(?:[.,]\d+)?\s*(?:kv|v|mva|kva|mw|kw|mvar|kvar|hz|a)\b',
        ' ',
        raw_text,
        flags=re.IGNORECASE
    )

    # Шаг 2: Удаляем обозначения фаз через точку (f.A, f.А, ph.B, ф.С) ДО замены точек!
    text = re.sub(r'\b(?:f|ph|ф)[.-][a-cа-с0-9]+\b', ' ', text, flags=re.IGNORECASE)

    # Шаг 3: Заменяем нижние подчёркивания, точки и слэши на пробелы (дефисы пока не трогаем!)
    text = re.sub(r'[_.\/\\|]+', ' ', text)

     # Шаг 3: Заменяем нижние подчёркивания, точки и слэши на пробелы (дефисы пока не трогаем!)
    text = re.sub(r'[_.\/\\|]+', ' ', text)

    # Шаг 3.5: Заменяем на пробел ТОЛЬКО дефисы, зажатые между непробельными символами с обеих сторон ("Kadiana-1").
    # Если пробел есть хотя бы с одной стороны (" - ", "- ", " -"), дефис остаётся!
    text = re.sub(r'(?<=\S)[-–—]+(?=\S)', ' ', text)

    # Шаг 4: Удаляем отдельные слова, в которых есть цифры
    text = re.sub(r'\b[a-zа-яё0-9]*\d[a-zа-яё0-9]*\b|#\d+', ' ', text, flags=re.IGNORECASE)

    # Шаг 5: Разбиваем строку на фразы по знакам препинания и по дефису с пробелом хотя бы с одной стороны
    segments = re.split(r'[,;()\[\]]|\s+[-–—]+\s*|[-–—]+\s+', text)
    
    extracted_names = []
    
    for segment in segments:
        words = segment.strip().split()
        clean_words = []
        
        for word in words:
            word_stripped = re.sub(r'^[^\w]+|[^\w]+$', '', word)
            word_lower = word_stripped.lower()
            
            is_caps_abbr = word_stripped.isupper() and (2 <= len(word_stripped) <= 5)
            is_cable = bool(CABLE_BRAND_RE.match(word_stripped))
            # Железобетонная страховка: в названии объекта не должно быть ни одной цифры
            has_digits = any(ch.isdigit() for ch in word_stripped)
            
            if (
                word_stripped
                and word_lower not in CIM_STOP_WORDS
                and not has_digits
                and len(word_stripped) > 1
                and not is_caps_abbr
                and not is_cable
                and not is_common_english_word(word_stripped)
                and not is_common_russian_word(word_stripped)
            ):
                clean_words.append(word_stripped)
            else:
                if clean_words:
                    extracted_names.append(" ".join(clean_words))
                    clean_words = []
                    
        if clean_words:
            extracted_names.append(" ".join(clean_words))
            
    return list(dict.fromkeys(extracted_names))

def generate_new_name(root_tag: str, tag: str, original_str: str):

    tag_type, tag = tag.split('.')
    tag_type = tag_type.lower()
    tag = tag.lower()

    original_str = original_str.split(',')

    parts = []
    for i in original_str:
        parts.append(i.strip())
    line_string = ' '.join(parts)

    parts = []
    for i in original_str:
        part = read_dict(names_dict, i.strip())
        if part:
            parts.append(part)
    new_string = ', '.join(parts)

    if not new_string:
        if root_tag == 'Customer' and tag == 'name':
            original_str = original_str[0].split()
            if len(original_str) == 3 and line_string.istitle() and not re.search(r'["«»№@#$%^&*()_+=/\\]', line_string):
                new_string = generate_person_name()
            else:
                new_string = generate_company_name()

            update_dict(names_dict, line_string, new_string)

        elif root_tag == 'ServiceLocation':
            if tag_type == 'streetdetail':
                if tag == 'buildingname':
                    new_string = line_string
                elif tag == 'name':
                    new_string = generate_street()

            elif tag_type == 'towndetail':
                if tag == 'country':
                    new_string = generate_country()
                elif tag == 'name':
                    new_string = generate_city()
                elif tag == 'stateorprovince':
                    new_string = generate_province()

            if new_string:
                update_dict(names_dict, line_string, new_string)

        elif tag == 'name':
            names = extract_names_from_cim(line_string)
            if len(names) > 0:
                #print(f'{line_string} -!- {names}')
                log.write(f'Найдены названия в {line_string} -распознано- {', '.join(names)}\n')
                for i in names:
                    new_name = read_dict(names_dict, i)
                    if not new_name:
                        new_name = generate_energoobject_name()
                        line_string = line_string.replace(i, new_name)
                        update_dict(names_dict, i, new_name)
                        print(f'Генерация: замена названий в {original_str} --> {line_string}')
                    else:
                        line_string = line_string.replace(i, new_name)
                new_string = line_string
                

    if not new_string: return None

    print(f'Замена ({root_tag}): {original_str} --> {new_string}')
    return new_string

def process(xml_file_path, end_file_path):
    nsmap = {
        'rdf' : 'http://www.w3.org/1999/02/22-rdf-syntax-ns#', 
        'md' : 'http://iec.ch/TC57/61970-552/ModelDescription/1#', 
        'cim' : 'http://iec.ch/TC57/2014/CIM-schema-cim16#',
        'cim17' : 'http://iec.ch/TC57/CIM100#',
        'me' : 'http://monitel.com/2014/schema-cim16#',
        'rf' : 'http://gost.ru/2019/schema-cim01#',
        'rh' : 'http://rushydro.ru/2015/schema-cim16#', 
        'so' : 'http://so-ups.ru/2015/schema-cim16#'
    }

    count = 0
    xml_obj_stack = deque()
    buffer = BytesIO()
    root_buffer = BytesIO()
    context = etree.iterparse(xml_file_path, events=('start', 'end'))

    with open(end_file_path, 'ab') as f:
        with etree.xmlfile(root_buffer, encoding='utf-8') as xf:

            root = next(context)[1]

            with xf.element(root.tag, nsmap=nsmap):
                xf.write('\n')

        start_byte = root_buffer.getvalue()[:-10]
        end_byte = root_buffer.getvalue()[-10:]
        root_buffer.close()

        f.write(start_byte)

        for event, elem in context:

            if event == 'start':
                if len(xml_obj_stack) == 0:
                    xml_object = etree.Element('{' + nsmap['rdf'] + '}RDF', nsmap=nsmap)
                    xml_obj_stack.append(xml_object)
                
                xml_object = etree.SubElement(xml_obj_stack[-1], elem.tag, elem.attrib)
                xml_object.text = elem.text
                                        
                if xml_object.text is not None and xml_object.text.strip():
                    root_tag = xml_obj_stack[1].tag.split('}')[-1]
                    tag = xml_object.tag.split('}')[-1]

                    generated_text = generate_new_name(root_tag, tag, xml_object.text)
                    if generated_text:
                        log.write(f'{xml_object.text} --> {generated_text}\n')
                        xml_object.text = generated_text
                    else:
                        log.write(f'Внимание: {xml_object.text} --> не найдено название. Объект: {root_tag}:{tag}\n')

                xml_obj_stack.append(xml_object)
                
            if event == 'end':
                if len(xml_obj_stack) > 0:
                    xml_object = xml_obj_stack.pop()

                    if len(xml_obj_stack) == 1:
                        xml_object = xml_obj_stack.pop()

                        xml_tree = etree.ElementTree(xml_object)
                        etree.indent(xml_tree, space='  ')
                        xml_tree.write(buffer, encoding='utf-8')

                        buffer_string = buffer.getvalue()[len(start_byte):-len(end_byte) - 1]
                        f.write(buffer_string)
                        f.write(b'\n')

                        buffer.seek(0)
                        buffer.truncate()

                count += 1

                elem.clear()

                while elem.getprevious() is not None:
                    parent = elem.getparent()
                    if parent is not None:
                        del parent[0]
                    else:
                        break

        f.write(end_byte)

mimesis_g_ru = Generic(Locale.RU)
mimesis_g_en = Generic(Locale.EN)

start_time = time.strftime('%H-%M', time.localtime(time.time()))

names_dict = {}

CIM_STOP_WORDS = set()

with open('blacklist.txt', 'r', encoding='utf-8') as blacklist_file:

    while True:
        line = blacklist_file.readline()
        if not line:
            break
        CIM_STOP_WORDS.add(line[:-1].lower())


CABLE_BRAND_RE = re.compile(
    r'^(?:'
    r'(?:ts|ц)?(?:a|а)?(?:aab|asb|pvp|vvg|kvb|sb|ashv|vbshv|pvbshv|sip|aso|asu|ask|askp|'
    r'ааб|асб|пвп|ввг|квб|сб|аашв|вбшв|пвбшв|сип|асо|асу|аск)[a-zа-яё]*'
    r'|[a-zа-яё]*(?:shv|bshv|ng|frls|lsltx|шв|бшв|нг)'
    r')$',
    re.IGNORECASE
)

try:

    log = open(f'logs\\log{start_time}.txt', 'a', encoding='utf-8')
    dict_log = open(f'logs\\dict_log{start_time}.txt', 'a', encoding='utf-8')

except FileNotFoundError:

    os.mkdir('logs')
    log = open(f'logs\\log{start_time}.txt', 'a', encoding='utf-8')
    dict_log = open(f'logs\\dict_log{start_time}.txt', 'a', encoding='utf-8')

try:
    dir = os.path.dirname(os.path.abspath(__file__)) + '\\'
    file_name = dir + input('Введите название файла для обработки (с расширением .xml) >> ')
    end_file_name = dir + input('Введите название файла для сохранения (с расширением .xml) >> ')
    process(file_name, end_file_name)

except FileNotFoundError:
    print('Файл не найден. Завершение работы')

for i in names_dict.keys():
    dict_log.write(f'{i} --- {names_dict[i]}\n')

dict_log.close()
log.close()

print(f'\n\t--- Работа завершена. Результаты:\n{end_file_name} - результат работы\nlogs\\log{start_time}.txt - логи работы\nlogs\\dict_log{start_time}.txt - итоговый словарь')