
import os
import re

from fastapi import UploadFile

from controller.ProjectController import ProjectController
from models import ResponseSignal
from .BaseController import BaseController


class DataController(BaseController):

    def __init__(self):
        super().__init__()
        self.size_scale = 1048576

    def validate_aploaded_file(self, file: UploadFile):

        if file.content_type not in self.app_settings.FILE_ALLOWED_TYPES:
            return False, ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value

        if file.size > self.app_settings.FILE_MAX_SIZE * self.size_scale:
            return False, ResponseSignal.FILE_SIZE_EXCEEDED.value

        return True, ResponseSignal.FILE_VALIDATION_SUCCESS.value

    def generate_unique_filenpath(
        self,
        orig_file_name: str,
        project_id: str
    ):
        random_filename = self.generate_random_string()

        project_path = ProjectController().get_project_path(
            project_id=project_id
        )

        cleaned_file_name = self.get_clean_file_name(
            orig_file_name=orig_file_name
        )

        new_file_path = os.path.join(
            project_path,
            random_filename + "_" + cleaned_file_name
        )

        while os.path.exists(new_file_path):
            random_filename = self.generate_random_string()

            new_file_path = os.path.join(
                project_path,
                random_filename + "_" + cleaned_file_name
            )

        return new_file_path, random_filename + "_" + cleaned_file_name

    def get_clean_file_name(self, orig_file_name: str):

        # Remove special characters except underscore and dot
        cleaned_file_name = re.sub(
            r'[^\w.]',
            '',
            orig_file_name.strip()
        )

        # Replace spaces with underscore
        cleaned_file_name = cleaned_file_name.replace(" ", "_")

        return cleaned_file_name
