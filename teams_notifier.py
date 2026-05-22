import os
import json
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

class TeamsNotifier:
    def __init__(self, queue_dir, test_recipient=None):
        self.queue_dir = queue_dir
        self.test_recipient = test_recipient
        os.makedirs(self.queue_dir, exist_ok=True)

    def process_and_queue(self, pbi_data, mandala_data):
        """
        Processes both indicators, groups them by professional,
        formats a premium Markdown checklist, and saves it as a JSON file in the OneDrive queue folder.
        """
        # Dictionary to aggregate everything by professional (case-insensitive keys, matching emails)
        # e.g., "ivan.santos@db1.com.br" or "Ivan Santos"
        professionals_data = {}

        # 1. Group Power BI discrepancies
        for item in pbi_data:
            prof = item["profissional"]
            if not prof:
                continue
                
            # Standardize professional name/key
            prof_key = prof.strip()
            if prof_key not in professionals_data:
                professionals_data[prof_key] = {
                    "name": prof_key,
                    "discrepancies": [],
                    "overdue_deliverables": []
                }
            professionals_data[prof_key]["discrepancies"].append(item)

        # 2. Group Mandala overdue items
        for item in mandala_data:
            prof = item["profissional"]
            # Mandala might return "N/A" or an email
            if not prof or prof == "N/A":
                # If we cannot map, skip or allocate to a generic list
                prof_key = "Outros / Sem Responsável"
            else:
                prof_key = prof.strip()
                
            if prof_key not in professionals_data:
                professionals_data[prof_key] = {
                    "name": prof_key,
                    "discrepancies": [],
                    "overdue_deliverables": []
                }
            professionals_data[prof_key]["overdue_deliverables"].append(item)

        # Build notification messages
        notifications = []
        
        for key, info in professionals_data.items():
            name = info["name"]
            discrepancies = info["discrepancies"]
            overdue = info["overdue_deliverables"]
            
            # Format target email
            # If we have a test recipient configured, we override ALL recipients to this email (for safety in testing!)
            if self.test_recipient:
                target_email = self.test_recipient
                logging.info(f"Test mode active: Overriding recipient '{key}' to '{self.test_recipient}'")
            else:
                # If the key is already an email, use it. Otherwise, construct it or fallback
                if "@" in key:
                    target_email = key
                else:
                    # Clean name to build email (e.g. "Ivan Santos" -> "ivan.santos@db1.com.br")
                    cleaned_name = key.lower().replace(" ", ".")
                    # Remove accents if any
                    import unicodedata
                    cleaned_name = "".join(
                        c for c in unicodedata.normalize('NFD', cleaned_name)
                        if unicodedata.category(c) != 'Mn'
                    )
                    target_email = f"{cleaned_name}@db1.com.br"

            # Create highly aesthetic and clear Markdown message
            message = []
            message.append(f"### 🔔 **Checklist de Pendências - Indicadores Semanais**")
            message.append(f"Olá, **{name.split('@')[0].replace('.', ' ').title()}**!")
            message.append("Identificamos algumas pendências nos seus indicadores de time que precisam de atenção. Por favor, verifique o checklist abaixo:\n")
            
            # Indicator 1 section
            if discrepancies:
                message.append("#### **1. Divergência de Horas (Task vs Mandala)** ⚠️")
                message.append("_Existe divergência entre suas horas registradas no Task e no Mandala nos seguintes dias. Por favor, faça os ajustes:_")
                for d in discrepancies:
                    message.append(f"- [ ] **Dia {d['data']}**: Divergência apontada: **{d['divergencia']}**")
                message.append("")
            else:
                message.append("#### **1. Divergência de Horas (Task vs Mandala)** ✅")
                message.append("— _Nenhuma divergência identificada! Parabéns!_\n")
                
            # Indicator 2 section
            if overdue:
                message.append("#### **2. Entregas em Aberto Atrasadas** 📅")
                message.append("_Você possui entregas atrasadas que constam como abertas no Mandala. Atualize o status ou a data de entrega:_")
                for o in overdue:
                    message.append(f"- [ ] **{o['entregavel']}** (Prazo original: {o['data_limite']})")
                message.append("")
            else:
                message.append("#### **2. Entregas em Aberto Atrasadas** ✅")
                message.append("— _Nenhuma entrega atrasada identificada!_\n")
                
            message.append("---")
            message.append("> 💡 *Este é um aviso automático gerador pela automação de indicadores. Por favor, regularize as pendências nas ferramentas de origem.*")

            full_msg = "\n".join(message)
            
            notifications.append({
                "recipient": target_email,
                "message": full_msg,
                "original_resource": name
            })

        if not notifications:
            logging.info("No notifications to queue. Excellent, all indicators are green!")
            return None

        # Write to JSON file in the OneDrive queue folder
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"teams_queue_{timestamp}.json"
        filepath = os.path.join(self.queue_dir, filename)
        
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(notifications, f, indent=4, ensure_ascii=False)
            logging.info(f"Queued {len(notifications)} notifications in OneDrive file: {filepath}")
            return filepath
        except Exception as e:
            logging.error(f"Failed to write notifications queue file: {e}")
            return None

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    
    queue_dir = os.getenv("ONEDRIVE_QUEUE_DIR", "./TeamsQueue")
    test_email = os.getenv("TEST_RECIPIENT", "ivan.santos@db1.com.br")
    
    notifier = TeamsNotifier(queue_dir, test_email)
    
    # Mock test data
    test_pbi = [
        {"profissional": "Ivan Santos", "data": "18/05/2026", "divergencia": "-1.5h"},
        {"profissional": "Ivan Santos", "data": "19/05/2026", "divergencia": "0.5h"},
    ]
    test_mandala = [
        {"profissional": "ivan.santos@db1.com.br", "entregavel": "Ajuste na Tela de Vendas", "data_limite": "15/05/2026"},
    ]
    
    print("Running test notifier...")
    file_created = notifier.process_and_queue(test_pbi, test_mandala)
    print(f"Test output file: {file_created}")
