
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg') # Use non-interactive backend
import matplotlib.pyplot as plt
import os
import subprocess
import shutil
import argparse

def parse_mqsim_results(file_path):
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
        results = {}

        # helper to safely extract text values from XML elements
        def _get_text(node, tag, default='0'):
            el = node.find(tag)
            return el.text if (el is not None and el.text is not None) else default

        # Host IO Flow results
        flows = []
        total_host_write_bytes = 0.0
        for flow in root.findall('.//Host.IO_Flow'):
            name = _get_text(flow, 'Name', '')
            # protect against missing or malformed numeric fields
            try:
                iops = float(_get_text(flow, 'IOPS', '0'))
            except ValueError:
                iops = 0.0
            try:
                bandwidth = float(_get_text(flow, 'Bandwidth', '0')) / (1024*1024)
            except ValueError:
                bandwidth = 0.0
            try:
                latency = float(_get_text(flow, 'Device_Response_Time', '0'))
            except ValueError:
                latency = 0.0
            try:
                write_bytes = float(_get_text(flow, 'Bytes_Transferred_Write', '0'))
            except ValueError:
                write_bytes = 0.0

            flow_info = {
                'name': name,
                'iops': iops,
                'bandwidth': bandwidth, # MB/s
                'latency': latency, # us
                'write_bytes': write_bytes
            }
            flows.append(flow_info)
            total_host_write_bytes += write_bytes
        results['flows'] = flows
        
        # FTL results
        ftl = root.find('.//SSDDevice.FTL')
        if ftl is not None:
            # Note: Issued_Flash_Program_CMD represents total physical writes (Host + GC)
            # Issued_Flash_Program_CMD_For_Mapping is metadata writes
            # Page_Capacity in ssdconfig.xml is 4096 (4KB)
            try:
                phy_write_cmd = int(ftl.get('Issued_Flash_Program_CMD', 0))
            except Exception:
                phy_write_cmd = 0
            page_size = 4096
            phy_write_bytes = phy_write_cmd * page_size

            waf = None
            if total_host_write_bytes > 0:
                waf = phy_write_bytes / total_host_write_bytes

            try:
                read_cmd = int(ftl.get('Issued_Flash_Read_CMD', 0))
            except Exception:
                read_cmd = 0
            try:
                erase_cmd = int(ftl.get('Issued_Flash_Erase_CMD', 0))
            except Exception:
                erase_cmd = 0
            try:
                cmt_hits = int(ftl.get('CMT_Hits', 0))
            except Exception:
                cmt_hits = 0
            try:
                cmt_misses = int(ftl.get('CMT_Misses', 0))
            except Exception:
                cmt_misses = 0

            results['ftl'] = {
                'read_cmd': read_cmd,
                'prog_cmd': phy_write_cmd,
                'erase_cmd': erase_cmd,
                'cmt_hits': cmt_hits,
                'cmt_misses': cmt_misses,
                'waf': waf
            }
            
        return results
    except Exception as e:
        print(f"Error parsing {file_path}: {e}")
        return None

def run_mqsim(mqsim_exe='MQSim.exe', ssd_config='ssdconfig.xml', workload_def='workload.xml'):
    # If XMLs already exist, skip simulation.
    if os.path.exists('workload_scenario_1.xml') and os.path.exists('workload_scenario_2.xml'):
        print('Result XML already exist, skip MQSim execution.')
        return True

    # Locate executable
    if not shutil.which(mqsim_exe):
        if not os.path.isfile(mqsim_exe):
            print(f'MQSim executable not found: {mqsim_exe}')
            return False

    cmd = [mqsim_exe, '-i', ssd_config, '-w', workload_def]
    print('Running MQSim:', ' '.join(cmd))
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        print(proc.stdout)
        if proc.stderr:
            print(proc.stderr)
        return True
    except subprocess.CalledProcessError as e:
        print('MQSim execution failed:')
        print(e.stdout)
        print(e.stderr)
        return False

def plot_results(scenario1_data, scenario2_data, output_file='mqsim_analysis.png'):
    if not scenario1_data or not scenario2_data:
        print("Missing data for plotting")
        return

    # Create a figure with multiple subplots
    fig, axs = plt.subplots(2, 3, figsize=(18, 12))
    plt.subplots_adjust(hspace=0.4, wspace=0.3)

    labels = []
    iops = []
    latency = []
    bandwidth = []
    
    for f in scenario1_data['flows']:
        labels.append(f'S1: {f["name"].split(".")[-1]}')
        iops.append(f['iops'])
        latency.append(f['latency'])
        bandwidth.append(f['bandwidth'])
    for f in scenario2_data['flows']:
        labels.append(f'S2: {f["name"].split(".")[-1]}')
        iops.append(f['iops'])
        latency.append(f['latency'])
        bandwidth.append(f['bandwidth'])

    # 1. IOPS Comparison
    colors = ['blue'] * len(scenario1_data['flows']) + ['green'] * len(scenario2_data['flows'])
    axs[0, 0].bar(labels, iops, color=colors)
    axs[0, 0].set_title('IOPS Comparison')
    axs[0, 0].set_ylabel('IOPS')
    axs[0, 0].tick_params(axis='x', rotation=45)

    # 2. Latency Comparison
    axs[0, 1].bar(labels, latency, color=colors)
    axs[0, 1].set_title('Average Latency Comparison')
    axs[0, 1].set_ylabel('Latency (us)')
    axs[0, 1].tick_params(axis='x', rotation=45)

    # 3. WAF Comparison
    waf_labels = ['Scenario 1', 'Scenario 2']
    waf_values = [scenario1_data['ftl']['waf'], scenario2_data['ftl']['waf']]
    axs[0, 2].bar(waf_labels, waf_values, color=['blue', 'green'])
    axs[0, 2].set_title('Write Amplification Factor (WAF)')
    axs[0, 2].set_ylabel('WAF Value')

    # 4. Bandwidth Comparison
    axs[1, 0].bar(labels, bandwidth, color=colors)
    axs[1, 0].set_title('Bandwidth Comparison')
    axs[1, 0].set_ylabel('Bandwidth (MB/s)')
    axs[1, 0].tick_params(axis='x', rotation=45)

    # 5. CMT Hit Rate
    cmt1 = scenario1_data['ftl']
    cmt2 = scenario2_data['ftl']
    hit_rate1 = (cmt1['cmt_hits'] / (cmt1['cmt_hits'] + cmt1['cmt_misses'])) * 100 if (cmt1['cmt_hits'] + cmt1['cmt_misses']) > 0 else 0
    hit_rate2 = (cmt2['cmt_hits'] / (cmt2['cmt_hits'] + cmt2['cmt_misses'])) * 100 if (cmt2['cmt_hits'] + cmt2['cmt_misses']) > 0 else 0
    
    axs[1, 1].bar(['S1 CMT Hit%', 'S2 CMT Hit%'], [hit_rate1, hit_rate2], color=['blue', 'green'])
    axs[1, 1].set_title('CMT Hit Rate (%)')
    axs[1, 1].set_ylim(0, 100)

    # 6. Flash Commands (Scenario 2)
    if 'ftl' in scenario2_data:
        ftl = scenario2_data['ftl']
        cmd_labels = ['Read', 'Program', 'Erase']
        cmd_counts = [ftl['read_cmd'], ftl['prog_cmd'], ftl['erase_cmd']]
        axs[1, 2].pie(cmd_counts, labels=cmd_labels, autopct='%1.1f%%', startangle=140)
        axs[1, 2].set_title('Flash Command Dist. (S2)')

    plt.tight_layout()
    plt.savefig(output_file)
    print(f"Chart saved as {output_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run MQSim (if needed) and visualize results.')
    parser.add_argument('--mqsim-exe', default='MQSim.exe', help='MQSim executable path')
    parser.add_argument('--ssd-config', default='ssdconfig.xml', help='SSD configuration XML file')
    parser.add_argument('--workload-def', default='workload.xml', help='Workload scenario definition XML file')
    parser.add_argument('--output-chart', default='mqsim_analysis.png', help='Output chart image file')
    args = parser.parse_args()

    if not run_mqsim(mqsim_exe=args.mqsim_exe, ssd_config=args.ssd_config, workload_def=args.workload_def):
        print('MQSim execution failed, aborting.')
        exit(1)

    s1 = parse_mqsim_results('workload_scenario_1.xml')
    s2 = parse_mqsim_results('workload_scenario_2.xml')
    if s1 and s2:
        plot_results(s1, s2, output_file=args.output_chart)
    else:
        print('Failed to load results for one or both scenarios.')
