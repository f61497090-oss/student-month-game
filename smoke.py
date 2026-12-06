import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parent
URL = (ROOT / 'index.html').as_uri()
CHROME = os.getenv('CHROME_BIN') or shutil.which('google-chrome') or shutil.which('chromium')
OUT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else None


def clean(text):
    return ' '.join(text.split())


def snap(page, name):
    if OUT:
        page.screenshot(path=OUT / f'{name}.png', animations='disabled')


def assert_layout(page):
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth'), 'Horizontal overflow'


def run(browser, *, viewport, profile, random_value, mobile):
    context = browser.new_context(
        viewport=viewport, is_mobile=mobile, has_touch=mobile, locale='ru-RU', offline=True,
        device_scale_factor=2 if mobile else 1,
    )
    page = context.new_page()
    errors, network = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
    page.on('request', lambda request: network.append(request.url) if request.url.startswith('http') else None)
    page.add_init_script(f'Math.random = () => {random_value};')
    page.goto(URL)
    assert 'Месяц жизни' in page.locator('h1').inner_text()
    assert_layout(page)
    project = page.get_by_role('dialog', name='О проекте')
    assert project.is_visible()
    assert page.locator('#project').evaluate("(dialog) => dialog.matches(':modal')")
    credit = 'Учебный проект студентов группы 0462-062 · ПсковГУ · 2026'
    assert credit in project.inner_text()
    assert credit in page.locator('footer').inner_text()
    if mobile:
        snap(page, '07-project-mobile')
    project.get_by_role('button', name='Начать', exact=True).click()
    assert not project.is_visible()
    page.reload()
    assert project.is_visible()
    project.get_by_role('button', name='Закрыть окно о проекте').click()
    assert not project.is_visible()
    page.reload()
    assert project.is_visible()
    page.mouse.click(5, 5)
    assert not project.is_visible()
    if not mobile:
        snap(page, '01-start')
    page.get_by_role('button', name='Как играть').click()
    assert page.get_by_text('Те же 10 поездок стоили 380 ₽', exact=False).is_visible()
    page.get_by_role('button', name='Закрыть правила').click()
    assert not page.locator('#help').is_visible()
    page.get_by_role('button', name='Начать игру').click()
    assert page.locator('[data-profile]').count() == 3
    assert_layout(page)
    page.locator(f'[data-profile="{profile}"]').click()
    expected_history = ['Месяц начинается', 'Скидка на продукты', 'Сломался зарядник'] if mobile else [
        'Месяц начинается', 'Сломался зарядник', 'Расходы на лекарства',
    ]
    expected_history.append('Новый тариф на автобус')
    for week in range(4):
        assert page.locator('h1').inner_text() == expected_history[week]
        assert str(week + 1) in page.locator('[aria-current=step]').inner_text()
        if not mobile and week == 3:
            assert '380 ₽ → 440 ₽' in clean(page.locator('.event-detail').inner_text())
            snap(page, '03-event')
        page.locator('[data-action="play"]').click()
        for decision in range(5):
            assert page.locator('.step-top').inner_text().startswith(f'Решение {decision + 1} из 5')
            promo = mobile and week == 1 and decision == 0
            selection = (0 if promo else 2) if mobile else (1 if week == 3 and decision == 1 else 0)
            if promo:
                assert clean(page.locator('[data-option="0"] del').inner_text()) == '834 ₽'
                assert '750 ₽' in clean(page.locator('[data-option="0"] .option-price').inner_text())
                previous = clean(page.locator('.live').inner_text())
            page.locator(f'[data-option="{selection}"]').click()
            if promo:
                value = lambda amount: int(''.join(filter(str.isdigit, amount)))
                assert value(previous) - value(page.locator('.live').inner_text()) == 750
            assert page.locator('.feedback').is_visible() and page.locator('.live').is_visible()
            assert page.locator('.option:disabled').count() == 3
            assert_layout(page)
            if week == 0 and decision == 0:
                snap(page, '05-mobile' if mobile else '02-week')
            page.locator('[data-action="next"]').click()
    assert page.locator('h1').inner_text() == 'Что изменилось?'
    assert len(page.locator('.takeaway').all()) == 3
    assert_layout(page)
    if mobile:
        assert page.locator('.live.negative').is_visible()
        assert 'Дефицит' in page.locator('.sum').inner_text()
        snap(page, '06-mobile-final')
    else:
        # Week one: 6×135 + 10×38 + 94 = 1284; same basket at end: 6×149 + 10×44 + 97 = 1431.
        # Actual purchases: 1284 + 1329 + 1374 + (6×149 + 8×44 + 97) = 5330.
        # Add housing (1300) and events (670 + 420): 7720 spent and 6280 remaining.
        assert clean(page.locator('#personal').inner_text()) == '+11,45%'
        assert '+147 ₽' in clean(page.locator('.stat.feature').inner_text())
        assert '380 ₽ → 440 ₽' in clean(page.locator('.chart-row').nth(1).inner_text())
        assert clean(page.locator('#actual').inner_text()) == '7 720 ₽'
        assert clean(page.locator('#balance-result').inner_text()) == '6 280 ₽'
        assert 'Потратил на 1 002 ₽ больше' in clean(page.locator('.baseline').inner_text())
        snap(page, '04-final')
    page.get_by_role('button', name='Сыграть ещё').click()
    assert page.locator('[data-profile]').count() == 3 and not page.locator('.live').count()
    assert not errors, errors
    assert not network, network
    context.close()


if __name__ == '__main__':
    if not CHROME:
        raise SystemExit('Chrome/Chromium not found; set CHROME_BIN.')
    if OUT and not OUT.is_dir():
        raise SystemExit('Create the screenshot directory before running.')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
        run(browser, viewport={'width':1440,'height':1000}, profile=0, random_value=0, mobile=False)
        print('Chrome 1440 px, file:// офлайн: 20 решений; вручную сверено +147 ₽ (+11,45%), расходы 7 720 ₽, остаток 6 280 ₽.')
        run(browser, viewport={'width':375,'height':812}, profile=1, random_value=.999, mobile=True)
        print('Chrome 375 px, file:// офлайн: 20 решений, акция, дефицит и перезапуск; без ошибок консоли и сетевых запросов.')
        print('Окно «О проекте» проверено при загрузке и перезагрузке на обеих ширинах: кнопка, крестик, клик вне окна; подпись в футере совпадает.')
