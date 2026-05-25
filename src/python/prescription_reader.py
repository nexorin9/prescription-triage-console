"""
处方数据读取模块
从 CSV/JSON 文件读取处方数据并转换为 Python dataclass
"""

import csv
import json
from pathlib import Path
from typing import List, Optional

from data_models import Prescription, DrugItem, RenalFunction


class PrescriptionReader:
    """处方数据读取器"""

    def __init__(self):
        self._prescriptions: List[Prescription] = []

    def load_prescriptions_from_csv(self, csv_path: str) -> List[Prescription]:
        """
        从 CSV 文件读取处方数据

        Args:
            csv_path: CSV 文件路径

        Returns:
            List[Prescription]: 处方列表

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 数据格式错误
        """
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")

        prescriptions = []
        with open(path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    prescription = self._parse_csv_row(row)
                    if self.validate_prescription(prescription):
                        prescriptions.append(prescription)
                except (ValueError, KeyError) as e:
                    # Skip invalid rows, log for debugging
                    continue

        self._prescriptions = prescriptions
        return prescriptions

    def load_prescriptions_from_json(self, json_path: str) -> List[Prescription]:
        """
        从 JSON 文件读取处方数据

        Args:
            json_path: JSON 文件路径

        Returns:
            List[Prescription]: 处方列表

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 数据格式错误
        """
        path = Path(json_path)
        if not path.exists():
            raise FileNotFoundError(f"JSON file not found: {json_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Handle both single prescription and list of prescriptions
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get('prescriptions', [data])
        else:
            raise ValueError("Invalid JSON format")

        prescriptions = []
        for item in items:
            try:
                prescription = self._parse_json_item(item)
                if self.validate_prescription(prescription):
                    prescriptions.append(prescription)
            except (ValueError, KeyError) as e:
                continue

        self._prescriptions = prescriptions
        return prescriptions

    def _parse_csv_row(self, row: dict) -> Prescription:
        """解析 CSV 行数据"""
        # Parse drug_list from JSON string
        drug_list_json = row.get('drug_list', '[]')
        drug_list = self._parse_drug_list(drug_list_json)

        # Parse renal_function from JSON string
        renal_function_json = row.get('renal_function', '{}')
        renal_function = self._parse_renal_function(renal_function_json)

        return Prescription(
            prescription_id=row.get('prescription_id', ''),
            patient_id=row.get('patient_id', ''),
            drug_list=drug_list,
            renal_function=renal_function,
            create_time=row.get('create_time', '')
        )

    def _parse_json_item(self, item: dict) -> Prescription:
        """解析 JSON 条目"""
        drug_list = self._parse_drug_list(item.get('drug_list', '[]'))
        renal_function = self._parse_renal_function(item.get('renal_function', '{}'))

        return Prescription(
            prescription_id=item.get('prescription_id', ''),
            patient_id=item.get('patient_id', ''),
            drug_list=drug_list,
            renal_function=renal_function,
            create_time=item.get('create_time', '')
        )

    def _parse_drug_list(self, drug_list_input) -> List[DrugItem]:
        """解析药品列表"""
        if isinstance(drug_list_input, str):
            drug_data = json.loads(drug_list_input)
        else:
            drug_data = drug_list_input

        drugs = []
        for item in drug_data:
            drug = DrugItem(
                drug_code=item.get('drug_code', ''),
                drug_name=item.get('drug_name', ''),
                dose=float(item.get('dose', 0)),
                unit=item.get('unit', ''),
                route=item.get('route', '')
            )
            drugs.append(drug)
        return drugs

    def _parse_renal_function(self, renal_input) -> RenalFunction:
        """解析肾功能数据"""
        if isinstance(renal_input, str):
            renal_data = json.loads(renal_input)
        else:
            renal_data = renal_input

        return RenalFunction(
            eGFR=renal_data.get('eGFR'),
            creatinine=renal_data.get('creatinine'),
            urea=renal_data.get('urea'),
            ALT=renal_data.get('ALT'),
            AST=renal_data.get('AST')
        )

    def validate_prescription(self, p: Prescription) -> bool:
        """
        验证处方数据格式

        Args:
            p: Prescription 对象

        Returns:
            bool: 是否有效
        """
        if not p.prescription_id or not p.prescription_id.strip():
            return False

        if not p.patient_id or not p.patient_id.strip():
            return False

        if not isinstance(p.drug_list, list) or len(p.drug_list) == 0:
            return False

        for drug in p.drug_list:
            if not drug.drug_code or not drug.drug_name:
                return False
            if drug.dose <= 0:
                return False

        return True

    def get_prescriptions(self) -> List[Prescription]:
        """获取已加载的处方列表"""
        return self._prescriptions

    def get_prescription_by_id(self, prescription_id: str) -> Optional[Prescription]:
        """根据 ID 获取处方"""
        for p in self._prescriptions:
            if p.prescription_id == prescription_id:
                return p
        return None

    def filter_by_patient_id(self, patient_id: str) -> List[Prescription]:
        """根据患者 ID 筛选处方"""
        return [p for p in self._prescriptions if p.patient_id == patient_id]