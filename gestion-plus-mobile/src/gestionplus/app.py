import toga
from toga.style import Pack

from .local import MobileServer


class GestionPlus(toga.App):
    def startup(self):
        self.server = MobileServer(self.paths.data)
        self.server.start()
        self.on_exit = self.close_session
        self.main_window = toga.MainWindow(title=self.formal_name)
        view = toga.WebView(on_navigation_starting=self.server.navigate, style=Pack(flex=1))
        self.main_window.content = view
        self.main_window.show()
        view.url = self.server.origin + self.server.start_path

    def close_session(self, _app, **_kwargs):
        self.server.stop()
        return True


def main():
    return GestionPlus()
