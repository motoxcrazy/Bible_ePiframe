from modules.base.pluginbase import PluginBase
from modules.base.configbase import ConfigBase
from misc.configproperty import ConfigProperty
from misc.constants import Constants
from PIL import Image, ImageDraw, ImageFont, ImageColor
from misc.logs import Logs
from modules.convertmanager import ConvertManager
from modules.pidmanager import PIDManager
import requests


class Plugin(PluginBase):

    name = "Bible ePiframe"
    author = "motoxcrazy"
    description = "Displays verse of the day on the change of frame"
    site = "https://github.com/motoxcrazy/Bible_ePiframe"
    info = "Uses free API from https://beta.ourmanna.com/"

    __MARGIN = 30
    __POSITION_VALUES = [0, 1, 2, 3]
    __COLORS = {"WHITE": 255, "BLACK": 0}
    __BASE_URL = "https://beta.ourmanna.com/api/v1/get?format=json&order=daily"

    class PluginConfigManager(ConfigBase):
        # building settings according to config.default file
        # notice that referring to plugin class is done with self.main_class
        def load_settings(self):
            self.SETTINGS = [
                ConfigProperty(
                    "is_enabled", self, prop_type=ConfigProperty.BOOLEAN_TYPE
                ),
                ConfigProperty(
                    "position",
                    self,
                    dependency="is_enabled",
                    prop_type=ConfigProperty.INTEGER_TYPE,
                    possible=self.main_class.get_positions(),
                ),
                ConfigProperty(
                    "font",
                    self,
                    dependency="is_enabled",
                    minvalue=8,
                    prop_type=ConfigProperty.INTEGER_TYPE,
                ),
                ConfigProperty(
                    "font_color",
                    self,
                    dependency="is_enabled",
                    possible=self.main_class.get_colors(),
                ),
            ]

    def __init__(
        self,
        path: str,
        pid_manager: PIDManager,
        logging: Logs,
        global_config: ConfigBase,
    ):

        super().__init__(
            path, pid_manager, logging, global_config
        )  # default constructor

    # config possible values methods
    def get_positions(self):
        return self.__POSITION_VALUES

    def get_colors(self):
        return [key.lower() for key in self.__COLORS.keys()]

    @staticmethod
    def __get_response_json(url: str, timeout: int):
        try:
            return_value = requests.get(url, timeout=timeout)
            return_value.raise_for_status()
        except requests.ConnectionError:
            return_value = None

        return return_value.json() if return_value else None

    def __send_request(self, baseurl, timeout):
        url = baseurl
        self.__data = self.__get_response_json(url, timeout)

    # Overwriting only postprocess method
    def postprocess_photo(
        self,
        final_photo: str,
        width: int,
        height: int,
        is_horizontal: bool,
        convert_manager: ConvertManager,
        photo,
        id_label: str,
        creation_label: str,
        source_label: str,
    ):
        self.__send_request(
            self.__BASE_URL, Constants.CHECK_CONNECTION_TIMEOUT
        )  # getting request from API with timeout
        if self.__data:
            verse_details = self.__data['verse']['details']
            versetext = verse_details['text']
            reference = verse_details['reference']
            version = verse_details['version']

            image = Image.open(final_photo)
            if not is_horizontal:
                image = image.transpose(
                    Image.ROTATE_90
                    if self.global_config.getint("rotation") == 90
                    else Image.ROTATE_270
                )  # rotating image if frame not in horizontal position
            draw = ImageDraw.Draw(image)
            font = ImageFont.truetype(
                "static/fonts/NotoSans-SemiCondensed.ttf", self.config.getint("font")
            )  # existing ePiframe font is loaded

            image_width, image_height = image.size

            text = "{} - {}{}".format(
                versetext,
                reference,
                version
            )
            size = draw.textlength(text, font=font)  # calculating text width

            x = self.__MARGIN
            y = self.__MARGIN

            if self.config.getint("position") in [1, 3]:
                x = image_width - size - self.__MARGIN

            if self.config.getint("position") in [2, 3]:
                y = image_height - self.__MARGIN - self.config.getint("font")

            fill_color = self.__COLORS[
                self.config.get("font_color").upper()
            ]  # getting fill and stroke colors...
            stroke_color = (
                self.__COLORS["WHITE"] + self.__COLORS["BLACK"]
            ) - fill_color

            stroke = ImageColor.getcolor(
                {value: key for key, value in self.__COLORS.items()}[stroke_color],
                image.mode,
            )  # ...according to the image mode (can be black & white)
            fill = ImageColor.getcolor(self.config.get("font_color"), image.mode)

            draw.text(
                (x, y), text, font=font, fill=fill, stroke_width=2, stroke_fill=stroke
            )  # drawing text

            if not is_horizontal:
                image = image.transpose(
                    Image.ROTATE_270
                    if self.global_config.getint("rotation") == 90
                    else Image.ROTATE_90
                )  # rotating back if in vertical position

            image.save(final_photo)  # saving as final photo
