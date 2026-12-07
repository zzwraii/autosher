/**
 * ТОЧКА ВХОДА клиентского приложения АвтоШер.
 * ENTRY POINT of the AutoSher client application.
 *
 * Подключается последним (после data/, services/, ui/) и только запускает инициализацию.
 * Loaded last (after data/, services/, ui/) and only starts the initialisation.
 */

/**
 * Загрузить автопарк и отрисовать каталог и списки выбора.
 * Load the fleet and render the catalogue and select lists.
 */
async function initCatalog() {
    try {
        const cars = await CarService.load();
        renderCarCards(cars);
        renderCarSelects();
    } catch (error) {
        document.getElementById('carsGrid').innerHTML = `<p class="cars-loading">Не удалось загрузить автопарк: ${escapeHtml(error.message)}</p>`;
        showToast('Не удалось загрузить автопарк', 'error');
    }
}

/**
 * Восстановить сессию пользователя и его активную поездку.
 * Restore the user's session and their active ride.
 */
async function initSession() {
    await AuthService.restore();
    if (AuthService.isLoggedIn()) await RideService.refresh().catch(() => null);
    checkAuth();
}

// Запуск после построения DOM. / Start once the DOM is built.
document.addEventListener('DOMContentLoaded', () => {
    initGlobalUiListeners();
    initCarActions();
    initChat();
    initLazyMap();
    initCatalog();
    initSession();
});
