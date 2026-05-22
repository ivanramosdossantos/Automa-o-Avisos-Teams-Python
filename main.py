import os
import sys
import logging
from dotenv import load_dotenv
from extractor import IndicatorsExtractor
from teams_notifier import TeamsNotifier

# Set up logging to console
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

def main():
    logging.info("==============================================")
    logging.info("INICIANDO AUTOMATIZAÇÃO DE INDICADORES DE TIME")
    logging.info("==============================================")

    # 1. Load Configurations
    load_dotenv()
    
    edge_user_data_dir = os.getenv("EDGE_USER_DATA_DIR")
    edge_profile = os.getenv("EDGE_PROFILE", "Default")
    pbi_url = os.getenv("POWERBI_URL")
    mandala_url = os.getenv("MANDALA_URL")
    queue_dir = os.getenv("ONEDRIVE_QUEUE_DIR")
    test_recipient = os.getenv("TEST_RECIPIENT")

    # Basic validations
    if not edge_user_data_dir or not os.path.exists(edge_user_data_dir):
        logging.error(f"Erro: O diretório do perfil do Edge não foi configurado corretamente no arquivo .env ou não existe: {edge_user_data_dir}")
        sys.exit(1)
    if not pbi_url or not mandala_url:
        logging.error("Erro: As URLs do Power BI ou Mandala não foram configuradas no arquivo .env.")
        sys.exit(1)
    if not queue_dir:
        logging.error("Erro: A pasta da fila do OneDrive (ONEDRIVE_QUEUE_DIR) não está configurada no arquivo .env.")
        sys.exit(1)

    # Setup directories
    exports_dir = os.path.join(os.path.dirname(__file__), "exports")
    
    # 2. Extract Data
    extractor = IndicatorsExtractor(
        user_data_dir=edge_user_data_dir,
        profile_name=edge_profile,
        download_dir=exports_dir
    )
    
    # Extract Power BI
    logging.info("\n--- [ETAPA 1/2] Extraindo Indicadores do Power BI (Task vs Mandala) ---")
    pbi_data = []
    try:
        pbi_data = extractor.extract_powerbi_discrepancies(pbi_url)
        logging.info(f"Sucesso! Extraídos {len(pbi_data)} registros do Power BI.")
    except Exception as e:
        logging.error(f"Falha ao extrair dados do Power BI: {e}", exc_info=True)

    # Extract Mandala
    logging.info("\n--- [ETAPA 2/2] Extraindo Indicadores do Mandala (Entregas Atrasadas) ---")
    mandala_data = []
    try:
        mandala_data = extractor.extract_mandala_overdue(mandala_url)
        logging.info(f"Sucesso! Extraídas {len(mandala_data)} entregas atrasadas do Mandala.")
    except Exception as e:
        logging.error(f"Falha ao extrair dados do Mandala: {e}", exc_info=True)

    # 3. Process and Queue Notifications
    logging.info("\n--- [PROCESSAMENTO] Formatando Mensagens e Adicionando à Fila ---")
    notifier = TeamsNotifier(queue_dir=queue_dir, test_recipient=test_recipient)
    
    queue_file = notifier.process_and_queue(pbi_data, mandala_data)
    
    if queue_file:
        logging.info(f"\n✅ SUCESSO! Fila gerada no OneDrive:")
        logging.info(f"👉 {queue_file}")
        logging.info("\nAssim que o Power Automate sincronizar, os alertas privados serão enviados no Microsoft Teams.")
    else:
        logging.info("\n🎉 Tudo limpo! Nenhum indicador com pendência foi encontrado para notificação.")
        
    logging.info("\n==============================================")
    logging.info("PROCESSO CONCLUÍDO COM SUCESSO")
    logging.info("==============================================")

if __name__ == "__main__":
    main()
