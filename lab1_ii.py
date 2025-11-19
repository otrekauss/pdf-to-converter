import os
import sys
import io
import tempfile
from PIL import Image, ImageEnhance, ImageFilter, ImageStat
import PyPDF2
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
import fitz  # PyMuPDF

def is_grayscale_pdf(pdf_path, color_threshold=0.05, sample_pages=5):
    """
    Проверяет, является ли PDF черно-белым или в оттенках серого
    Возвращает True если файл уже черно-белый
    """
    try:
        doc = fitz.open(pdf_path)
        
        # Ограничиваем количество проверяемых страниц для скорости
        pages_to_check = min(sample_pages, len(doc))
        color_pages_found = 0
        
        for page_num in range(pages_to_check):
            page = doc.load_page(page_num)
            
            # Получаем информацию о странице
            page_text = page.get_text()
            
            # Проверяем наличие цветных элементов через изображение
            pix = page.get_pixmap(matrix=fitz.Matrix(1, 1))  # Низкое разрешение для скорости
            
            # Конвертируем в PIL Image для анализа
            img_data = pix.tobytes("ppm")
            img = Image.open(io.BytesIO(img_data))
            
            if has_color_content(img, color_threshold):
                color_pages_found += 1
            
            # Если нашли несколько цветных страниц, прерываем проверку
            if color_pages_found >= max(1, pages_to_check // 3):
                doc.close()
                return False
        
        doc.close()
        
        # Если нашли цветные страницы - файл цветной
        return color_pages_found == 0
        
    except Exception as e:
        print(f"Ошибка при проверке цветности PDF: {e}")
        return False  # В случае ошибки считаем файл цветным для безопасности

def has_color_content(image, threshold=0.05):
    """
    Проверяет, содержит ли изображение значительное количество цветов
    """
    # Конвертируем в RGB если нужно
    if image.mode != 'RGB':
        rgb_image = image.convert('RGB')
    else:
        rgb_image = image
    
    # Получаем статистику по каналам
    stat = ImageStat.Stat(rgb_image)
    
    # Вычисляем стандартное отклонение для каждого канала
    # В черно-белом изображении все каналы должны быть примерно одинаковы
    stddev = stat.stddev
    
    # Если стандартные отклонения сильно различаются - есть цвет
    max_std = max(stddev)
    min_std = min(stddev)
    
    # Разница между максимальным и минимальным стандартным отклонением
    if max_std > 0:
        color_variance = (max_std - min_std) / max_std
    else:
        color_variance = 0
    
    # Также проверяем разницу между средними значениями каналов
    mean = stat.mean
    mean_diff = max(mean) - min(mean)
    
    # Комбинированная проверка
    has_color = (color_variance > threshold) or (mean_diff > 10)
    
    return has_color

def is_already_a4_size(pdf_path):
    """
    Проверяет, соответствует ли размер страниц формату A4
    """
    try:
        doc = fitz.open(pdf_path)
        a4_width, a4_height = A4
        
        for page_num in range(min(3, len(doc))):  # Проверяем первые 3 страницы
            page = doc[page_num]
            rect = page.rect
            page_width = rect.width
            page_height = rect.height
            
            # Допустимое отклонение от размера A4 (5%)
            tolerance = 0.05
            a4_ratio = a4_width / a4_height
            
            # Проверяем размер и соотношение сторон
            width_ok = abs(page_width - a4_width) / a4_width < tolerance
            height_ok = abs(page_height - a4_height) / a4_height < tolerance
            ratio_ok = abs((page_width / page_height) - a4_ratio) / a4_ratio < tolerance
            
            if not (width_ok and height_ok and ratio_ok):
                doc.close()
                return False
        
        doc.close()
        return True
        
    except Exception as e:
        print(f"Ошибка при проверке размера страниц: {e}")
        return False

def analyze_pdf(pdf_path):
    """
    Анализирует PDF файл и возвращает информацию о нем
    """
    print(f"Анализ файла: {os.path.basename(pdf_path)}")
    
    try:
        doc = fitz.open(pdf_path)
        is_grayscale = is_grayscale_pdf(pdf_path)
        is_a4 = is_already_a4_size(pdf_path)
        page_count = len(doc)
        doc.close()
        
        print(f"  • Страниц: {page_count}")
        print(f"  • Цветность: {'Черно-белый' if is_grayscale else 'Цветной'}")
        print(f"  • Формат: {'A4' if is_a4 else 'Другой'}")
        
        return {
            'is_grayscale': is_grayscale,
            'is_a4': is_a4,
            'page_count': page_count,
            'needs_conversion': not is_grayscale or not is_a4
        }
    
    except Exception as e:
        print(f"Ошибка при анализе PDF: {e}")
        return {'needs_conversion': True}  # В случае ошибки лучше конвертировать

def pdf_to_high_quality_images(pdf_path, dpi=300):
    """
    Конвертирует PDF в высококачественные изображения
    """
    images = []
    doc = fitz.open(pdf_path)
    
    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        # Увеличиваем DPI для лучшего качества
        mat = fitz.Matrix(dpi/72, dpi/72)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img_data = pix.tobytes("ppm")
        img = Image.open(io.BytesIO(img_data))
        images.append(img)
    
    doc.close()
    return images

def enhance_grayscale(image):
    """
    Улучшает изображение в оттенках серого с сохранением качества
    """
    # Конвертируем в оттенки серого (сохраняем все детали)
    gray_image = image.convert('L')
    
    # Улучшаем контрастность
    enhancer = ImageEnhance.Contrast(gray_image)
    gray_image = enhancer.enhance(1.2)
    
    # Улучшаем резкость
    enhancer = ImageEnhance.Sharpness(gray_image)
    gray_image = enhancer.enhance(1.1)
    
    return gray_image

def resize_to_a4_high_quality(image):
    """
    Изменяет размер изображения под формат A4 с максимальным качеством
    """
    a4_width, a4_height = A4
    
    # Рассчитываем размер с учетом полей (5% с каждой стороны)
    target_width = int(a4_width * 0.95)
    target_height = int(a4_height * 0.95)
    
    # Сохраняем пропорции
    img_ratio = image.width / image.height
    target_ratio = target_width / target_height
    
    if img_ratio > target_ratio:
        # Изображение шире
        new_width = target_width
        new_height = int(target_width / img_ratio)
    else:
        # Изображение выше
        new_height = target_height
        new_width = int(target_height * img_ratio)
    
    # Используем высококачественное масштабирование
    resized_image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    
    # Создаем белый фон A4
    background = Image.new('L', (int(a4_width), int(a4_height)), 255)
    
    # Центрируем изображение на фоне
    x_offset = (background.width - resized_image.width) // 2
    y_offset = (background.height - resized_image.height) // 2
    background.paste(resized_image, (x_offset, y_offset))
    
    return background

def images_to_high_quality_pdf(images, output_path, quality=95):
    """
    Конвертирует список изображений в высококачественный PDF
    """
    c = canvas.Canvas(output_path, pagesize=A4)
    
    for i, img in enumerate(images):
        print(f"Добавление страницы {i+1} в PDF...")
        
        # Сохраняем временное изображение в высоком качестве
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as temp_file:
            temp_path = temp_file.name
            # Сохраняем с максимальным качеством
            img.save(temp_path, 'PNG', optimize=True, quality=quality)
        
        try:
            img_reader = ImageReader(temp_path)
            img_width, img_height = img_reader.getSize()
            
            # Масштабируем изображение под размер A4
            a4_width, a4_height = A4
            scale = min(a4_width / img_width, a4_height / img_height)
            scaled_width = img_width * scale
            scaled_height = img_height * scale
            
            # Центрируем изображение
            x = (a4_width - scaled_width) / 2
            y = (a4_height - scaled_height) / 2
            
            c.drawImage(img_reader, x, y, scaled_width, scaled_height, preserveAspectRatio=True)
            c.showPage()
        
        finally:
            # Удаляем временный файл
            if os.path.exists(temp_path):
                os.unlink(temp_path)
    
    c.save()

def optimize_for_text_and_images(image):
    """
    Оптимизирует изображение для лучшего отображения текста и графики
    """
    # Легкое повышение резкости для текста
    sharpened = image.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=3))
    
    # Автоматическая коррекция контраста
    from PIL import ImageOps
    optimized = ImageOps.autocontrast(sharpened, cutoff=2)
    
    return optimized

def convert_pdf_to_grayscale_a4(input_pdf, output_pdf=None, dpi=300, enhance_quality=True, force_conversion=False):
    """
    Основная функция конвертации PDF в оттенки серого формата A4
    """
    if output_pdf is None:
        name, ext = os.path.splitext(input_pdf)
        output_pdf = f"{name}_grayscale_a4{ext}"
    
    print(f"Обработка файла: {input_pdf}")
    
    # Анализируем файл
    analysis = analyze_pdf(input_pdf)
    
    # Проверяем, нужна ли конвертация
    if not force_conversion and not analysis.get('needs_conversion', True):
        print("Файл уже в черно-белом формате A4. Конвертация не требуется.")
        
        # Предлагаем скопировать файл или пропустить
        choice = input("Скопировать файл в выходную директорию? (y/n): ").strip().lower()
        if choice == 'y':
            import shutil
            shutil.copy2(input_pdf, output_pdf)
            print(f"Файл скопирован: {output_pdf}")
        else:
            print("Обработка пропущена.")
        return True
    
    print(f"Конвертация: {input_pdf} -> {output_pdf}")
    print(f"Качество: {dpi} DPI")
    
    try:
        # Конвертируем PDF в высококачественные изображения
        print("Извлечение страниц из PDF...")
        images = pdf_to_high_quality_images(input_pdf, dpi=dpi)
        
        processed_images = []
        
        # Обрабатываем каждое изображение
        for i, img in enumerate(images):
            print(f"Обработка страницы {i+1}/{len(images)}...")
            
            # Если файл уже черно-белый но не A4, пропускаем конвертацию в grayscale
            if analysis.get('is_grayscale', False):
                gray_img = img.convert('L')
            else:
                # Конвертируем в оттенки серого с улучшением качества
                gray_img = enhance_grayscale(img)
            
            # Дополнительная оптимизация для текста
            if enhance_quality:
                gray_img = optimize_for_text_and_images(gray_img)
            
            # Если файл уже A4, пропускаем изменение размера
            if analysis.get('is_a4', False):
                a4_img = gray_img
            else:
                # Изменяем размер под A4 с сохранением качества
                a4_img = resize_to_a4_high_quality(gray_img)
            
            processed_images.append(a4_img)
        
        # Создаем высококачественный PDF
        print("Создание PDF в оттенках серого...")
        images_to_high_quality_pdf(processed_images, output_pdf, quality=95)
        
        # Проверяем размер файла
        file_size = os.path.getsize(output_pdf) / (1024 * 1024)  # в MB
        print(f"Конвертация завершена: {output_pdf}")
        print(f"Размер файла: {file_size:.2f} MB")
        
    except Exception as e:
        print(f"Ошибка при конвертации: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

def batch_convert_pdfs(input_folder, output_folder=None, dpi=300, force_conversion=False):
    """
    Пакетная конвертация всех PDF файлов в папке
    """
    if output_folder is None:
        output_folder = os.path.join(input_folder, "grayscale_a4_output")
    
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
    
    pdf_files = [f for f in os.listdir(input_folder) if f.lower().endswith('.pdf')]
    
    if not pdf_files:
        print("PDF файлы не найдены в указанной папке")
        return
    
    print(f"Найдено {len(pdf_files)} PDF файлов для анализа")
    
    # Анализируем все файлы
    files_to_convert = []
    files_skipped = []
    
    for pdf_file in pdf_files:
        input_path = os.path.join(input_folder, pdf_file)
        analysis = analyze_pdf(input_path)
        
        if not force_conversion and not analysis.get('needs_conversion', True):
            files_skipped.append(pdf_file)
            print(f"  ✓ Пропущен (уже ЧБ A4): {pdf_file}")
        else:
            files_to_convert.append(pdf_file)
    
    print(f"\nФайлов для конвертации: {len(files_to_convert)}")
    print(f"Файлов пропущено: {len(files_skipped)}")
    
    if not files_to_convert:
        print("Все файлы уже в черно-белом формате A4.")
        return
    
    success_count = 0
    for pdf_file in files_to_convert:
        input_path = os.path.join(input_folder, pdf_file)
        output_path = os.path.join(output_folder, pdf_file)
        
        if convert_pdf_to_grayscale_a4(input_path, output_path, dpi=dpi, force_conversion=force_conversion):
            success_count += 1
    
    print(f"\nИтоги конвертации:")
    print(f"Успешно сконвертировано: {success_count}/{len(files_to_convert)} файлов")
    print(f"Пропущено (уже ЧБ A4): {len(files_skipped)} файлов")

def compare_quality():
    """
    Функция для сравнения качества с разными настройками
    """
    print("Доступные настройки качества:")
    print("1 - Высокое (300 DPI, подходит для текстовых документов)")
    print("2 - Среднее (200 DPI, баланс качества и размера)")
    print("3 - Максимальное (400 DPI, для документов с мелкими деталями)")
    
    choice = input("Выберите качество (1-3): ").strip()
    
    quality_map = {
        '1': 300,
        '2': 200, 
        '3': 400
    }
    
    return quality_map.get(choice, 300)

if __name__ == "__main__":
    print("Конвертер PDF в оттенки серого формата A4 (с проверкой цветности)")
    print("=" * 70)
    
    if len(sys.argv) > 1:
        # Конвертация указанного файла
        input_file = sys.argv[1]
        if os.path.isfile(input_file):
            dpi = compare_quality()
            
            # Проверяем наличие флага принудительной конвертации
            force = "--force" in sys.argv or "-f" in sys.argv
            
            convert_pdf_to_grayscale_a4(input_file, dpi=dpi, force_conversion=force)
        else:
            print("Указанный файл не найден")
    else:
        # Интерактивный режим
        print("Выберите режим:")
        print("1 - Конвертация одного файла")
        print("2 - Пакетная конвертация всех PDF в папке")
        
        choice = input("Введите номер (1 или 2): ").strip()
        
        dpi = compare_quality()
        
        # Спрашиваем о принудительной конвертации
        force_choice = input("Принудительно конвертировать все файлы? (y/n): ").strip().lower()
        force_conversion = force_choice == 'y'
        
        if choice == "1":
            pdf_path = input("Введите путь к PDF файлу: ").strip()
            if os.path.isfile(pdf_path):
                convert_pdf_to_grayscale_a4(pdf_path, dpi=dpi, force_conversion=force_conversion)
            else:
                print("Файл не найден!")
        
        elif choice == "2":
            folder_path = input("Введите путь к папке с PDF файлами: ").strip()
            if os.path.isdir(folder_path):
                batch_convert_pdfs(folder_path, dpi=dpi, force_conversion=force_conversion)
            else:
                print("Папка не найдена!")
        
        else:
            print("Неверный выбор")