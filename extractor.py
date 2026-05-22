import os
import time
import glob
import logging
import datetime
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from edge_profile_helper import copy_edge_profile
import openpyxl

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

class IndicatorsExtractor:
    def __init__(self, user_data_dir, profile_name, download_dir):
        self.user_data_dir = user_data_dir
        self.profile_name = profile_name
        self.download_dir = download_dir
        self.temp_profile_dir = os.path.join(os.path.dirname(__file__), ".edge_profile_temp")
        
        # Ensure download and temp dirs exist
        os.makedirs(self.download_dir, exist_ok=True)
        
        # Capture screenshots folder for debugging
        self.screenshots_dir = os.path.join(os.path.dirname(__file__), "debug_screenshots")
        os.makedirs(self.screenshots_dir, exist_ok=True)

    def _prepare_session(self):
        """Copies the Edge profile to avoid lock errors."""
        logging.info("Preparing browser session profile...")
        copy_edge_profile(self.user_data_dir, self.profile_name, self.temp_profile_dir)
        return os.path.join(self.temp_profile_dir)

    def take_screenshot(self, page, name):
        """Saves a screenshot for debugging."""
        path = os.path.join(self.screenshots_dir, f"{name}_{int(time.time())}.png")
        try:
            page.screenshot(path=path, full_page=True)
            logging.info(f"Screenshot saved: {path}")
        except Exception as e:
            logging.error(f"Failed to take screenshot {name}: {e}")

    def extract_powerbi_discrepancies(self, url):
        """
        Navigates to Power BI, locates the discrepancies table,
        triggers 'Export data' (downloads Excel), and parses it.
        """
        profile_path = self._prepare_session()
        data = []
        
        logging.info("Starting Playwright for Power BI...")
        with sync_playwright() as p:
            # We launch using system Edge via channel="msedge"
            context = p.chromium.launch_persistent_context(
                user_data_dir=profile_path,
                channel="msedge",
                headless=False,  # Must be visible to authenticate and interact
                args=["--start-maximized"],
                no_viewport=True
            )
            
            page = context.new_page()
            logging.info(f"Opening Power BI URL: {url}")
            page.goto(url)
            
            # Wait for Power BI report to render
            logging.info("Waiting for Power BI dashboard to render (30s)...")
            page.wait_for_timeout(30000) # Give plenty of time for report loading
            
            self.take_screenshot(page, "powerbi_loaded")
            
            try:
                # Power BI tables are usually embedded in 'visual-container-component' or '.vcBody'
                # Let's find all visual containers
                visuals = page.query_selector_all("visual-container-component, .visual-container, div[data-visual-type]")
                logging.info(f"Found {len(visuals)} visual containers on the dashboard.")
                
                # We will attempt to find the visual containing 'divergencia' or 'task'
                target_visual = None
                for idx, visual in enumerate(visuals):
                    text_content = visual.inner_text()
                    logging.info(f"Visual [{idx}]: {text_content[:100].replace('\n', ' ')}...")
                    if "diverg" in text_content.lower() or "task" in text_content.lower() or "mandala" in text_content.lower():
                        logging.info(f"-> Selected Visual [{idx}] as potential target.")
                        target_visual = visual
                        break
                
                # If no matching text visual found, fallback to the largest visual or index 0
                if not target_visual and len(visuals) > 0:
                    logging.warning("No explicit match for 'divergencia' in visual texts. Falling back to the first visual container.")
                    target_visual = visuals[0]
                
                if target_visual:
                    # Hover over the visual to make the header menu (ellipsis) appear
                    target_visual.hover()
                    page.wait_for_timeout(1000)
                    
                    # Try to locate the ellipsis button (...)
                    # Power BI ellipsis selectors:
                    # - button.vcMenuBtn
                    # - i.pbi-glyph-more
                    # - button[title="Mais opções"] or button[title="More options"]
                    ellipsis = target_visual.query_selector("button.vcMenuBtn, button[title*='Mais opç'], button[title*='More opt'], .pbi-glyph-more")
                    if not ellipsis:
                        # Search page-wide as a fallback
                        ellipsis = page.query_selector("button[title*='Mais opç'], button[title*='More opt']")
                        
                    if ellipsis:
                        logging.info("Found More options (...) button. Clicking it...")
                        ellipsis.click()
                        page.wait_for_timeout(2000)
                        self.take_screenshot(page, "powerbi_ellipsis_clicked")
                        
                        # Now look for "Export data" or "Exportar dados" in the popup menu
                        # Power BI menu item selectors:
                        # - .menu-item, button[role="menuitem"], li[role="menuitem"]
                        export_btn = page.query_selector("button:has-text('Exportar'), button:has-text('Export'), div[role='menuitem']:has-text('Export')")
                        
                        if export_btn:
                            logging.info("Found 'Export data' option. Clicking it...")
                            # Expecting download
                            with page.expect_download() as download_info:
                                export_btn.click()
                                # Sometimes Power BI opens an Export dialog where we have to click another "Export" button
                                page.wait_for_timeout(1000)
                                confirm_export = page.query_selector("button.primary:has-text('Exportar'), button:has-text('Export')")
                                if confirm_export:
                                    logging.info("Confirming export in dialog...")
                                    confirm_export.click()
                                    
                            download = download_info.value
                            download_path = os.path.join(self.download_dir, download.suggested_filename)
                            download.save_as(download_path)
                            logging.info(f"Successfully downloaded Power BI export to: {download_path}")
                            
                            # Parse Excel
                            data = self._parse_powerbi_excel(download_path)
                        else:
                            logging.error("Could not find 'Export data' button in Power BI popup menu.")
                    else:
                        logging.error("Could not find ellipsis (...) menu for the Power BI visual.")
                else:
                    logging.error("No visual containers found on the page.")
            except Exception as e:
                logging.error(f"Error during Power BI extraction: {e}", exc_info=True)
                self.take_screenshot(page, "powerbi_error")
            finally:
                context.close()
                
        return data

    def _parse_powerbi_excel(self, file_path):
        """Parses the downloaded Power BI Excel sheet into structured data."""
        data = []
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True)
            sheet = wb.active
            logging.info(f"Parsing Excel sheet: {sheet.title}")
            
            rows = list(sheet.rows)
            if not rows:
                return data
                
            # Identify headers
            headers = [cell.value for cell in rows[0]]
            logging.info(f"Excel Headers: {headers}")
            
            # Map column names (case-insensitive) to retrieve Name, Date, Divergence
            name_idx, date_idx, diff_idx = -1, -1, -1
            
            for idx, h in enumerate(headers):
                if not h:
                    continue
                h_lower = str(h).lower()
                if "nome" in h_lower or "profissional" in h_lower or "colaborador" in h_lower or "resource" in h_lower:
                    name_idx = idx
                elif "data" in h_lower or "date" in h_lower or "dia" in h_lower:
                    date_idx = idx
                elif "diverg" in h_lower or "dif" in h_lower or "horas" in h_lower or "diferença" in h_lower or "delta" in h_lower:
                    diff_idx = idx
            
            # Fallback index mapping if not found
            if name_idx == -1: name_idx = 0
            if date_idx == -1 and len(headers) > 1: date_idx = 1
            if diff_idx == -1 and len(headers) > 2: diff_idx = 2
            
            logging.info(f"Column index map -> Name: {name_idx}, Date: {date_idx}, Diff: {diff_idx}")
            
            for row in rows[1:]:
                vals = [cell.value for cell in row]
                if len(vals) <= max(name_idx, date_idx, diff_idx):
                    continue
                    
                name = vals[name_idx]
                date_val = vals[date_idx]
                diff_val = vals[diff_idx]
                
                # Check for empty name or zero divergence
                if not name:
                    continue
                try:
                    # Filter out zero divergences (only keep actual discrepancies)
                    if diff_val is not None and float(diff_val) == 0.0:
                        continue
                except ValueError:
                    pass
                    
                # Format date neatly
                if isinstance(date_val, datetime.datetime):
                    date_str = date_val.strftime("%d/%m/%Y")
                else:
                    date_str = str(date_val) if date_val else "N/A"
                    
                data.append({
                    "profissional": str(name).strip(),
                    "data": date_str,
                    "divergencia": str(diff_val) if diff_val is not None else "Sim"
                })
                
            logging.info(f"Extracted {len(data)} discrepancy records from Power BI Excel.")
        except Exception as e:
            logging.error(f"Error parsing Power BI Excel: {e}", exc_info=True)
        return data

    def extract_mandala_overdue(self, url):
        """
        Navigates to Mandala, waits for the work items list to load,
        and parses overdue deliverables.
        """
        profile_path = self._prepare_session()
        data = []
        
        logging.info("Starting Playwright for Mandala...")
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profile_path,
                channel="msedge",
                headless=False,
                args=["--start-maximized"],
                no_viewport=True
            )
            
            page = context.new_page()
            logging.info(f"Opening Mandala URL: {url}")
            page.goto(url)
            
            # Wait for Mandala load (Azure DevOps dashboards can take 15s)
            logging.info("Waiting for Mandala dashboard to render (20s)...")
            page.wait_for_timeout(20000)
            
            self.take_screenshot(page, "mandala_loaded")
            
            try:
                # We extract the page's HTML to parse with BeautifulSoup
                html_content = page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Azure DevOps tables usually have grids like '.grid-row' or standard 'table' rows
                # Let's inspect for grid rows or standard tables
                grid_rows = soup.select(".grid-row, .work-item-row, tr")
                logging.info(f"Found {len(grid_rows)} candidate rows in Mandala HTML.")
                
                # Let's extract columns. We search for text matches containing overdue dates
                # Modern date parsing
                today = datetime.date.today()
                
                for idx, row in enumerate(grid_rows):
                    row_text = row.get_text(separator=" | ").strip()
                    if not row_text:
                        continue
                        
                    # Skip header rows
                    if "título" in row_text.lower() or "title" in row_text.lower():
                        continue
                        
                    # Let's parse columns.
                    # Since structure varies, we extract cells
                    cells = [c.get_text().strip() for c in row.find_all(["td", "div"]) if c.get_text().strip() and len(c.find_all()) <= 1]
                    
                    # If cells extraction from simple tags is empty, split row text
                    if not cells:
                        cells = [c.strip() for c in row_text.split("|") if c.strip()]
                        
                    if len(cells) < 3:
                        continue
                        
                    # Let's look for dates and statuses in cells
                    # Expected typical structure:
                    # [ID, Title, State, Date, Assigned To] or similar
                    
                    assigned_to = "N/A"
                    title = "N/A"
                    date_str = "N/A"
                    is_overdue = False
                    is_open = True
                    
                    # Let's try to analyze the text contents of the cells
                    for cell in cells:
                        # Check for emails or names
                        if "@db1.com.br" in cell or ("ivan.santos" in cell.lower()):
                            assigned_to = cell
                        
                        # Check for date format (dd/mm/yyyy or yyyy-mm-dd)
                        import re
                        date_match = re.search(r'(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})', cell)
                        if date_match:
                            date_str = date_match.group(1)
                            # Verify if overdue
                            try:
                                if "/" in date_str:
                                    item_date = datetime.datetime.strptime(date_str, "%d/%m/%Y").date()
                                else:
                                    item_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
                                
                                if item_date < today:
                                    is_overdue = True
                            except ValueError:
                                pass
                                
                        # Check status
                        if cell.lower() in ["concluído", "closed", "done", "resolved", "resolvido"]:
                            is_open = False
                            
                    # Let's pick a title: usually the longest non-date, non-email cell
                    text_cells = [c for c in cells if not re.search(r'(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})', c) and "@" not in c and c.lower() not in ["novo", "new", "aberto", "open", "active", "ativo"]]
                    if text_cells:
                        # Typically, the longest cell is the title
                        title = max(text_cells, key=len)
                        
                    # If this is open, assigned, and overdue
                    if is_open and is_overdue:
                        data.append({
                            "profissional": assigned_to,
                            "entregavel": title,
                            "data_limite": date_str
                        })
                        
                logging.info(f"Extracted {len(data)} overdue open items from Mandala.")
                
            except Exception as e:
                logging.error(f"Error during Mandala extraction: {e}", exc_info=True)
                self.take_screenshot(page, "mandala_error")
            finally:
                context.close()
                
        return data

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    
    src = os.getenv("EDGE_USER_DATA_DIR")
    profile = os.getenv("EDGE_PROFILE", "Default")
    
    extractor = IndicatorsExtractor(src, profile, "./exports")
    
    # Run test
    print("Extracting Power BI...")
    pbi_url = os.getenv("POWERBI_URL")
    pbi_data = extractor.extract_powerbi_discrepancies(pbi_url)
    print("Power BI Results:", pbi_data)
    
    print("\nExtracting Mandala...")
    mandala_url = os.getenv("MANDALA_URL")
    mandala_data = extractor.extract_mandala_overdue(mandala_url)
    print("Mandala Results:", mandala_data)
