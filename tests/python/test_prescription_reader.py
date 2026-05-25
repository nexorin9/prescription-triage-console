"""
处方读取模块单元测试
"""

import json
import tempfile
import os
from pathlib import Path

import pytest

from prescription_reader import PrescriptionReader
from data_models import Prescription, DrugItem, RenalFunction


class TestPrescriptionReader:
    """测试 PrescriptionReader 类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.reader = PrescriptionReader()

    def test_load_prescriptions_from_csv_basic(self):
        """测试基本 CSV 加载功能"""
        csv_content = """prescription_id,patient_id,drug_list,renal_function,create_time
RX001,<EXAMPLE_PATIENT_1>,"[{""drug_code"":""METFORMIN"",""drug_name"":""二甲双胍"",""dose"":850,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 90, ""creatinine"": 85}","2026-05-25T08:30:00"
RX002,<EXAMPLE_PATIENT_2>,"[{""drug_code"":""ASPIRIN"",""drug_name"":""阿司匹林"",""dose"":100,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 75}","2026-05-25T08:35:00"
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            prescriptions = self.reader.load_prescriptions_from_csv(csv_path)
            assert len(prescriptions) == 2
            assert prescriptions[0].prescription_id == 'RX001'
            assert prescriptions[0].patient_id == '<EXAMPLE_PATIENT_1>'
            assert len(prescriptions[0].drug_list) == 1
            assert prescriptions[0].drug_list[0].drug_code == 'METFORMIN'
            assert prescriptions[0].renal_function.eGFR == 90
        finally:
            os.unlink(csv_path)

    def test_load_prescriptions_from_csv_with_multiple_drugs(self):
        """测试多药品处方加载"""
        csv_content = """prescription_id,patient_id,drug_list,renal_function,create_time
RX003,<EXAMPLE_PATIENT_3>,"[{""drug_code"":""WARFARIN"",""drug_name"":""华法林"",""dose"":5,""unit"":""mg"",""route"":""oral""},{""drug_code"":""ASPIRIN"",""drug_name"":""阿司匹林"",""dose"":100,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 75}","2026-05-25T08:40:00"
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            prescriptions = self.reader.load_prescriptions_from_csv(csv_path)
            assert len(prescriptions) == 1
            assert len(prescriptions[0].drug_list) == 2
            assert prescriptions[0].drug_list[0].drug_code == 'WARFARIN'
            assert prescriptions[0].drug_list[1].drug_code == 'ASPIRIN'
        finally:
            os.unlink(csv_path)

    def test_load_prescriptions_from_json(self):
        """测试 JSON 加载功能"""
        json_content = [
            {
                "prescription_id": "RX100",
                "patient_id": "<EXAMPLE_PATIENT_JSON>",
                "drug_list": [
                    {"drug_code": "METFORMIN", "drug_name": "二甲双胍", "dose": 850, "unit": "mg", "route": "oral"}
                ],
                "renal_function": {"eGFR": 90, "creatinine": 85},
                "create_time": "2026-05-25T10:00:00"
            }
        ]
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(json_content, f)
            json_path = f.name

        try:
            prescriptions = self.reader.load_prescriptions_from_json(json_path)
            assert len(prescriptions) == 1
            assert prescriptions[0].prescription_id == 'RX100'
            assert prescriptions[0].drug_list[0].drug_code == 'METFORMIN'
        finally:
            os.unlink(json_path)

    def test_validate_prescription_valid(self):
        """测试有效处方验证"""
        prescription = Prescription(
            prescription_id="RX001",
            patient_id="<EXAMPLE_PATIENT_1>",
            drug_list=[
                DrugItem(drug_code="METFORMIN", drug_name="二甲双胍", dose=850, unit="mg", route="oral")
            ],
            renal_function=RenalFunction(eGFR=90),
            create_time="2026-05-25T08:30:00"
        )
        assert self.reader.validate_prescription(prescription) is True

    def test_validate_prescription_empty_id(self):
        """测试空处方 ID 验证失败"""
        prescription = Prescription(
            prescription_id="",
            patient_id="<EXAMPLE_PATIENT_1>",
            drug_list=[
                DrugItem(drug_code="METFORMIN", drug_name="二甲双胍", dose=850, unit="mg", route="oral")
            ],
            renal_function=RenalFunction(eGFR=90),
            create_time="2026-05-25T08:30:00"
        )
        assert self.reader.validate_prescription(prescription) is False

    def test_validate_prescription_empty_drug_list(self):
        """测试空药品列表验证失败"""
        prescription = Prescription(
            prescription_id="RX001",
            patient_id="<EXAMPLE_PATIENT_1>",
            drug_list=[],
            renal_function=RenalFunction(eGFR=90),
            create_time="2026-05-25T08:30:00"
        )
        assert self.reader.validate_prescription(prescription) is False

    def test_validate_prescription_zero_dose(self):
        """测试零剂量验证失败"""
        prescription = Prescription(
            prescription_id="RX001",
            patient_id="<EXAMPLE_PATIENT_1>",
            drug_list=[
                DrugItem(drug_code="METFORMIN", drug_name="二甲双胍", dose=0, unit="mg", route="oral")
            ],
            renal_function=RenalFunction(eGFR=90),
            create_time="2026-05-25T08:30:00"
        )
        assert self.reader.validate_prescription(prescription) is False

    def test_get_prescription_by_id(self):
        """测试按 ID 获取处方"""
        csv_content = """prescription_id,patient_id,drug_list,renal_function,create_time
RX001,<EXAMPLE_PATIENT_1>,"[{""drug_code"":""METFORMIN"",""drug_name"":""二甲双胍"",""dose"":850,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 90}","2026-05-25T08:30:00"
RX002,<EXAMPLE_PATIENT_2>,"[{""drug_code"":""ASPIRIN"",""drug_name"":""阿司匹林"",""dose"":100,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 75}","2026-05-25T08:35:00"
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            self.reader.load_prescriptions_from_csv(csv_path)
            result = self.reader.get_prescription_by_id("RX001")
            assert result is not None
            assert result.prescription_id == 'RX001'

            not_found = self.reader.get_prescription_by_id("RX999")
            assert not_found is None
        finally:
            os.unlink(csv_path)

    def test_filter_by_patient_id(self):
        """测试按患者 ID 筛选"""
        csv_content = """prescription_id,patient_id,drug_list,renal_function,create_time
RX001,<EXAMPLE_PATIENT_A>,"[{""drug_code"":""METFORMIN"",""drug_name"":""二甲双胍"",""dose"":850,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 90}","2026-05-25T08:30:00"
RX002,<EXAMPLE_PATIENT_B>,"[{""drug_code"":""ASPIRIN"",""drug_name"":""阿司匹林"",""dose"":100,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 75}","2026-05-25T08:35:00"
RX003,<EXAMPLE_PATIENT_A>,"[{""drug_code"":""WARFARIN"",""drug_name"":""华法林"",""dose"":5,""unit"":""mg"",""route"":""oral""}]","{""eGFR"": 80}","2026-05-25T08:40:00"
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            self.reader.load_prescriptions_from_csv(csv_path)
            filtered = self.reader.filter_by_patient_id("<EXAMPLE_PATIENT_A>")
            assert len(filtered) == 2
        finally:
            os.unlink(csv_path)

    def test_file_not_found_csv(self):
        """测试 CSV 文件不存在"""
        with pytest.raises(FileNotFoundError):
            self.reader.load_prescriptions_from_csv("/nonexistent/path/to/file.csv")

    def test_file_not_found_json(self):
        """测试 JSON 文件不存在"""
        with pytest.raises(FileNotFoundError):
            self.reader.load_prescriptions_from_json("/nonexistent/path/to/file.json")