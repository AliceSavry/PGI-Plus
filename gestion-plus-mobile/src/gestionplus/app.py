import asyncio
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys
import webbrowser

import toga
from toga.style import Pack

from .local import MobileServer

sys.path.insert(0, str(Path(__file__).with_name("core")))
import updates


class GestionPlus(toga.App):
    def startup(self):
        self.server = MobileServer(self.paths.data)
        self.server.start()
        self.on_exit = self.close_session
        self.main_window = toga.MainWindow(title=self.formal_name)
        view = toga.WebView(on_navigation_starting=self.server.navigate, style=Pack(flex=1))
        self.offered_version = None
        self.checking_update = False
        toolbar = toga.Button("Vérifier la mise à jour", on_press=self.verify_update)
        self.main_window.content = toga.Box(children=[toolbar, view], style=Pack(direction="column"))
        self.main_window.show()
        view.url = self.server.origin + self.server.start_path

    async def on_running(self):
        try:
            self.offered_version = self.current_version = updates.parse_version(version("gestionplus"))
        except PackageNotFoundError:
            return
        if self.offered_version is None:
            return
        await asyncio.sleep(2)
        while True:
            await self.check_update()
            await asyncio.sleep(updates.CHECK_INTERVAL / 1000)

    async def verify_update(self, _widget, **_kwargs):
        await self.check_update(manual=True)

    async def check_update(self, manual=False):
        if self.offered_version is None or self.checking_update:
            return
        self.checking_update = True
        try:
            available = await asyncio.to_thread(
                updates.latest_version,
                required_asset=lambda found: "GestionPlus-Android-" + ".".join(map(str, found)) + ".apk",
            )
            if available is None or available <= self.current_version:
                if manual:
                    message = ("Gestion Plus est à jour." if available is not None else
                               "La vérification est indisponible. Réessayez avec une connexion.")
                    await self.main_window.dialog(toga.InfoDialog("Vérifier la mise à jour", message))
                return
            if manual or available > self.offered_version:
                self.offered_version = max(self.offered_version, available)
                number = ".".join(map(str, available))
                accepted = await self.main_window.dialog(toga.QuestionDialog(
                    "Mise à jour de Gestion Plus",
                    f"Gestion Plus {number} est disponible. Ouvrir les téléchargements ?",
                ))
                if accepted:
                    webbrowser.open(updates.DOWNLOAD_PAGE)
        finally:
            self.checking_update = False

    def close_session(self, _app, **_kwargs):
        self.server.stop()
        return True


def main():
    return GestionPlus()
