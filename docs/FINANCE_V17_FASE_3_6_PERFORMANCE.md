# Finance V17 · Desempenho da Fase 3.6

Comparação dos pacotes instalados em ARM64 emulado em Docker Desktop sobre host AMD64. Os contêineres usam rede desabilitada, arquivos de testes em montagem somente leitura e bases SQLite descartáveis. A série original registrou três amostras por versão e dois pares em cada cenário concorrente de projeção.

As séries de controle em AMD64 e ARM64 nativos aparecem explicitamente nas linhas correspondentes. A referência usa `0.1.50-open-finance.1`, e a versão avaliada usa `0.1.51-open-finance.1`. A tabela informa segundos de relógio mais RSS máximo em MiB por processo de teste. A linha combinada usa o tempo de prévia e confirmação da mesma amostra. Com até sete observações, o p95 pelo método do posto mais próximo coincide com o máximo.

| Operação | Amostras ref./aval. | Ref. p50/p95/máx. | Aval. p50/p95/máx. | RSS ref./aval. | Δ p50/p95/máx. | Erros ref./aval. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Projeção 1 m. · Consulta com diagnóstico | 3 / 3 | 0,199 / 0,218 / 0,218 | 0,207 / 0,253 / 0,253 | 103,200 / 102,500 | +3,9% / +15,9% / +15,9% | 0 / 0 |
| Projeção 1 m. · Prévia | 3 / 3 | 0,230 / 0,254 / 0,254 | 0,232 / 0,232 / 0,232 | 103,200 / 102,500 | +0,9% / -8,4% / -8,4% | 0 / 0 |
| Projeção 12 m. · Consulta com diagnóstico | 3 / 3 | 1,506 / 1,544 / 1,544 | 1,670 / 1,813 / 1,813 | 103,200 / 104,500 | +10,9% / +17,5% / +17,5% | 0 / 0 |
| Projeção 12 m. · Prévia | 3 / 3 | 1,985 / 1,998 / 1,998 | 2,072 / 2,212 / 2,212 | 103,200 / 104,600 | +4,4% / +10,7% / +10,7% | 0 / 0 |
| Projeção 12 m. · Par anual idêntico | 2 / 2 | 4,165 / 4,266 / 4,266 | 3,644 / 3,749 / 3,749 | 114,900 / 114,100 | -12,5% / -12,1% / -12,1% | 0 / 0 |
| Projeção 12 m. · Par anual distinto | 2 / 2 | 3,983 / 4,009 / 4,009 | 3,857 / 3,938 / 3,938 | 115,000 / 114,300 | -3,1% / -1,8% / -1,8% | 0 / 0 |
| Projeção 12 m. · Par anual e mensal | 2 / 2 | 3,545 / 3,894 / 3,894 | 3,867 / 4,024 / 4,024 | 115,000 / 114,500 | +9,1% / +3,3% / +3,3% | 0 / 0 |
| Projeção 12 m. · Par anual e prévia | 2 / 2 | 4,189 / 4,529 / 4,529 | 4,290 / 4,348 / 4,348 | 115,000 / 114,500 | +2,4% / -4,0% / -4,0% | 0 / 0 |
| Projeção 36 m. · Consulta com diagnóstico | 3 / 3 | 5,171 / 5,501 / 5,501 | 5,258 / 5,294 / 5,294 | 115,000 / 114,600 | +1,7% / -3,8% / -3,8% | 0 / 0 |
| Projeção 36 m. · Prévia | 3 / 3 | 6,598 / 6,658 / 6,658 | 6,306 / 6,376 / 6,376 | 115,000 / 114,600 | -4,4% / -4,2% / -4,2% | 0 / 0 |
| Classificação 200 · Grupos REST | 3 / 3 | 0,297 / 0,339 / 0,339 | 0,275 / 0,363 / 0,363 | 102,300 / 101,000 | -7,2% / +6,9% / +6,9% | 0 / 0 |
| Classificação 200 · Cobertura REST | 3 / 3 | 0,258 / 0,337 / 0,337 | 0,277 / 0,296 / 0,296 | 102,300 / 101,000 | +7,6% / -12,0% / -12,0% | 0 / 0 |
| Classificação 200 · Grupos MCP | 3 / 3 | 0,338 / 0,568 / 0,568 | 0,309 / 0,620 / 0,620 | 102,300 / 101,000 | -8,5% / +9,1% / +9,1% | 0 / 0 |
| Classificação 200 · Prévia | 3 / 3 | 0,662 / 0,670 / 0,670 | 0,697 / 0,726 / 0,726 | 102,300 / 101,000 | +5,3% / +8,3% / +8,3% | 0 / 0 |
| Classificação 200 · Confirmação | 3 / 3 | 0,618 / 0,641 / 0,641 | 0,646 / 0,703 / 0,703 | 102,300 / 101,000 | +4,6% / +9,8% / +9,8% | 0 / 0 |
| Classificação 200 · Reversão | 3 / 3 | 0,192 / 0,194 / 0,194 | 0,209 / 0,212 / 0,212 | 102,300 / 101,000 | +8,9% / +9,5% / +9,5% | 0 / 0 |
| Classificação 500 · Grupos REST | 3 / 3 | 0,816 / 0,821 / 0,821 | 0,809 / 0,830 / 0,830 | 102,300 / 103,100 | -0,9% / +1,0% / +1,0% | 0 / 0 |
| Classificação 500 · Cobertura REST | 3 / 3 | 0,715 / 0,722 / 0,722 | 0,707 / 0,732 / 0,732 | 102,300 / 103,100 | -1,1% / +1,5% / +1,5% | 0 / 0 |
| Classificação 500 · Grupos MCP | 3 / 3 | 0,788 / 1,112 / 1,112 | 0,773 / 1,065 / 1,065 | 102,300 / 103,100 | -1,9% / -4,2% / -4,2% | 0 / 0 |
| Classificação 500 · Prévia | 3 / 3 | 1,860 / 1,947 / 1,947 | 1,851 / 1,956 / 1,956 | 102,300 / 103,100 | -0,5% / +0,4% / +0,4% | 0 / 0 |
| Classificação 500 · Confirmação | 3 / 3 | 1,766 / 1,877 / 1,877 | 1,680 / 1,742 / 1,742 | 102,300 / 103,100 | -4,9% / -7,2% / -7,2% | 0 / 0 |
| Classificação 500 · Reversão | 3 / 3 | 0,458 / 0,598 / 0,598 | 0,442 / 0,465 / 0,465 | 102,300 / 103,100 | -3,4% / -22,3% / -22,3% | 0 / 0 |
| Classificação 1200 · Grupos REST | 3 / 3 | 1,599 / 1,739 / 1,739 | 1,571 / 1,767 / 1,767 | 104,900 / 105,700 | -1,7% / +1,6% / +1,6% | 0 / 0 |
| Classificação 1200 · Cobertura REST | 3 / 3 | 1,603 / 1,760 / 1,760 | 1,568 / 1,633 / 1,633 | 104,900 / 105,700 | -2,2% / -7,2% / -7,2% | 0 / 0 |
| Classificação 1200 · Grupos MCP | 3 / 3 | 2,066 / 2,157 / 2,157 | 1,767 / 2,058 / 2,058 | 104,900 / 105,700 | -14,5% / -4,6% / -4,6% | 0 / 0 |
| Classificação 1200 · Prévia | 3 / 3 | 4,417 / 5,077 / 5,077 | 4,268 / 4,437 / 4,437 | 104,900 / 105,700 | -3,4% / -12,6% / -12,6% | 0 / 0 |
| Classificação 1200 · Confirmação | 3 / 3 | 4,111 / 4,488 / 4,488 | 3,889 / 3,912 / 3,912 | 104,900 / 105,700 | -5,4% / -12,8% / -12,8% | 0 / 0 |
| Classificação 1200 · Reversão | 3 / 3 | 0,994 / 0,997 / 0,997 | 0,931 / 0,959 / 0,959 | 104,900 / 105,700 | -6,3% / -3,8% / -3,8% | 0 / 0 |
| Classificação 2000 · Grupos REST | 3 / 3 | 2,521 / 2,626 / 2,626 | 3,200 / 3,320 / 3,320 | 108,600 / 109,900 | +26,9% / +26,4% / +26,4% | 0 / 0 |
| Classificação 2000 · Cobertura REST | 3 / 3 | 2,521 / 2,605 / 2,605 | 3,165 / 3,447 / 3,447 | 108,600 / 109,900 | +25,6% / +32,4% / +32,4% | 0 / 0 |
| Classificação 2000 · Grupos MCP | 3 / 3 | 2,559 / 3,139 / 3,139 | 3,197 / 3,325 / 3,325 | 108,600 / 109,900 | +24,9% / +5,9% / +5,9% | 0 / 0 |
| Classificação 2000 · Prévia | 3 / 3 | 7,415 / 7,737 / 7,737 | 7,774 / 8,440 / 8,440 | 108,600 / 109,900 | +4,8% / +9,1% / +9,1% | 0 / 0 |
| Classificação 2000 · Confirmação | 3 / 3 | 7,262 / 7,267 / 7,267 | 7,931 / 8,179 / 8,179 | 108,600 / 109,900 | +9,2% / +12,5% / +12,5% | 0 / 0 |
| Classificação 2000 · Reversão | 3 / 3 | 1,544 / 1,678 / 1,678 | 1,672 / 2,482 / 2,482 | 108,600 / 109,900 | +8,3% / +47,9% / +47,9% | 0 / 0 |
| Conciliação 20 · Prévia + confirmação | 3 / 3 | 0,448 / 0,838 / 0,838 | 0,590 / 1,142 / 1,142 | 103,100 / 102,800 | +31,6% / +36,3% / +36,3% | 0 / 0 |
| Conciliação 20 · Prévia | 3 / 3 | 0,219 / 0,638 / 0,638 | 0,312 / 0,830 / 0,830 | 103,100 / 102,800 | +42,5% / +30,1% / +30,1% | 0 / 0 |
| Conciliação 20 · Confirmação | 3 / 3 | 0,227 / 0,237 / 0,237 | 0,278 / 0,312 / 0,312 | 103,100 / 102,800 | +22,5% / +31,8% / +31,8% | 0 / 0 |
| Conciliação 20 · Prévia de reversão | 3 / 3 | 0,177 / 0,178 / 0,178 | 0,193 / 0,226 / 0,226 | 103,100 / 102,800 | +9,1% / +26,5% / +26,5% | 0 / 0 |
| Conciliação 20 · Confirmação de reversão | 3 / 3 | 0,189 / 0,265 / 0,265 | 0,248 / 0,249 / 0,249 | 103,100 / 102,800 | +31,1% / -6,1% / -6,1% | 0 / 0 |
| Conciliação 200 · Prévia + confirmação | 3 / 3 | 2,076 / 2,614 / 2,614 | 2,122 / 2,550 / 2,550 | 104,600 / 103,300 | +2,2% / -2,5% / -2,5% | 0 / 0 |
| Conciliação 200 · Prévia | 3 / 3 | 0,980 / 1,458 / 1,458 | 1,014 / 1,456 / 1,456 | 104,600 / 103,300 | +3,4% / -0,2% / -0,2% | 0 / 0 |
| Conciliação 200 · Confirmação | 3 / 3 | 1,151 / 1,156 / 1,156 | 1,095 / 1,108 / 1,108 | 104,600 / 103,300 | -4,9% / -4,2% / -4,2% | 0 / 0 |
| Conciliação 200 · Prévia de reversão | 3 / 3 | 0,716 / 0,738 / 0,738 | 0,738 / 0,757 / 0,757 | 104,600 / 103,300 | +3,1% / +2,7% / +2,7% | 0 / 0 |
| Conciliação 200 · Confirmação de reversão | 3 / 3 | 0,863 / 0,997 / 0,997 | 0,929 / 1,022 / 1,022 | 104,600 / 103,300 | +7,7% / +2,5% / +2,5% | 0 / 0 |
| Conciliação 500 · Prévia + confirmação | 3 / 3 | 4,987 / 5,443 / 5,443 | 5,588 / 6,007 / 6,007 | 106,700 / 106,400 | +12,1% / +10,4% / +10,4% | 0 / 0 |
| Conciliação 500 · Prévia | 3 / 3 | 2,472 / 2,660 / 2,660 | 2,657 / 3,069 / 3,069 | 106,700 / 106,400 | +7,5% / +15,4% / +15,4% | 0 / 0 |
| Conciliação 500 · Confirmação | 3 / 3 | 2,587 / 2,783 / 2,783 | 2,931 / 2,938 / 2,938 | 106,700 / 106,400 | +13,3% / +5,6% / +5,6% | 0 / 0 |
| Conciliação 500 · Prévia de reversão | 3 / 3 | 1,707 / 1,789 / 1,789 | 1,789 / 1,873 / 1,873 | 106,700 / 106,400 | +4,8% / +4,7% / +4,7% | 0 / 0 |
| Conciliação 500 · Confirmação de reversão | 3 / 3 | 2,232 / 2,504 / 2,504 | 2,287 / 2,589 / 2,589 | 106,700 / 106,400 | +2,5% / +3,4% / +3,4% | 0 / 0 |
| Conciliação 1200 · Prévia + confirmação | 3 / 3 | 11,517 / 11,748 / 11,748 | 10,304 / 10,774 / 10,774 | 116,300 / 117,000 | -10,5% / -8,3% / -8,3% | 0 / 0 |
| Conciliação 1200 · Prévia | 3 / 3 | 5,545 / 6,119 / 6,119 | 4,806 / 5,389 / 5,389 | 116,300 / 117,000 | -13,3% / -11,9% / -11,9% | 0 / 0 |
| Conciliação 1200 · Confirmação | 3 / 3 | 5,630 / 5,972 / 5,972 | 5,394 / 5,570 / 5,570 | 116,300 / 117,000 | -4,2% / -6,7% / -6,7% | 0 / 0 |
| Conciliação 1200 · Prévia de reversão | 3 / 3 | 3,777 / 3,910 / 3,910 | 3,468 / 3,487 / 3,487 | 116,300 / 117,000 | -8,2% / -10,8% / -10,8% | 0 / 0 |
| Conciliação 1200 · Confirmação de reversão | 3 / 3 | 4,453 / 5,234 / 5,234 | 4,409 / 4,437 / 4,437 | 116,300 / 117,000 | -1,0% / -15,2% / -15,2% | 0 / 0 |
| Conciliação 2000 · Prévia + confirmação | 3 / 3 | 19,840 / 19,889 / 19,889 | 18,709 / 19,857 / 19,857 | 130,000 / 130,000 | -5,7% / -0,2% / -0,2% | 0 / 0 |
| Conciliação 2000 · Prévia | 3 / 3 | 9,272 / 9,867 / 9,867 | 8,967 / 9,624 / 9,624 | 130,000 / 130,000 | -3,3% / -2,5% / -2,5% | 0 / 0 |
| Conciliação 2000 · Confirmação | 3 / 3 | 10,289 / 10,568 / 10,568 | 9,742 / 10,234 / 10,234 | 130,000 / 130,000 | -5,3% / -3,2% / -3,2% | 0 / 0 |
| Conciliação 2000 · Prévia de reversão | 3 / 3 | 6,685 / 6,722 / 6,722 | 5,857 / 9,740 / 9,740 | 130,000 / 130,000 | -12,4% / +44,9% / +44,9% | 0 / 0 |
| Conciliação 2000 · Confirmação de reversão | 3 / 3 | 8,451 / 8,556 / 8,556 | 7,590 / 12,821 / 12,821 | 130,000 / 130,000 | -10,2% / +49,9% / +49,9% | 0 / 0 |
| Regras 50 · Prévia + confirmação | 3 / 3 | 1,550 / 2,039 / 2,039 | 1,577 / 2,046 / 2,046 | 102,700 / 102,900 | +1,7% / +0,3% / +0,3% | 0 / 0 |
| Regras 50 · Prévia | 3 / 3 | 0,700 / 1,143 / 1,143 | 0,711 / 1,168 / 1,168 | 102,700 / 102,900 | +1,7% / +2,1% / +2,1% | 0 / 0 |
| Regras 50 · Confirmação | 3 / 3 | 0,880 / 0,896 / 0,896 | 0,866 / 0,878 / 0,878 | 102,700 / 102,900 | -1,6% / -2,0% / -2,0% | 0 / 0 |
| Conciliação ARM64 · repetição 20 · Prévia + confirmação | 7 / 7 | 0,363 / 0,774 / 0,774 | 0,381 / 0,886 / 0,886 | 102,600 / 103,100 | +4,8% / +14,6% / +14,6% | 0 / 0 |
| Conciliação ARM64 · repetição 20 · Prévia | 7 / 7 | 0,183 / 0,591 / 0,591 | 0,191 / 0,700 / 0,700 | 102,600 / 103,100 | +4,4% / +18,5% / +18,5% | 0 / 0 |
| Conciliação ARM64 · repetição 20 · Confirmação | 7 / 7 | 0,181 / 0,189 / 0,189 | 0,190 / 0,217 / 0,217 | 102,600 / 103,100 | +4,7% / +14,9% / +14,9% | 0 / 0 |
| Conciliação ARM64 · repetição 20 · Prévia de reversão | 7 / 7 | 0,148 / 0,156 / 0,156 | 0,159 / 0,172 / 0,172 | 102,600 / 103,100 | +7,6% / +10,3% / +10,3% | 0 / 0 |
| Conciliação ARM64 · repetição 20 · Confirmação de reversão | 7 / 7 | 0,162 / 0,164 / 0,164 | 0,176 / 0,188 / 0,188 | 102,600 / 103,100 | +8,8% / +14,8% / +14,8% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Grupos REST | 3 / 3 | 2,549 / 3,543 / 3,543 | 2,564 / 2,951 / 2,951 | 109,000 / 107,900 | +0,6% / -16,7% / -16,7% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Cobertura REST | 3 / 3 | 2,327 / 2,843 / 2,843 | 2,536 / 3,057 / 3,057 | 109,000 / 107,900 | +8,9% / +7,5% / +7,5% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Grupos MCP | 3 / 3 | 2,846 / 2,955 / 2,955 | 2,937 / 3,290 / 3,290 | 109,000 / 107,900 | +3,2% / +11,4% / +11,4% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Prévia | 3 / 3 | 7,031 / 7,892 / 7,892 | 7,217 / 7,394 / 7,394 | 109,000 / 107,900 | +2,6% / -6,3% / -6,3% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Confirmação | 3 / 3 | 6,529 / 7,319 / 7,319 | 6,659 / 6,682 / 6,682 | 109,000 / 107,900 | +2,0% / -8,7% / -8,7% | 0 / 0 |
| Classificação ARM64 · repetição 2000 · Reversão | 3 / 3 | 1,777 / 1,944 / 1,944 | 1,530 / 1,598 / 1,598 | 109,000 / 107,900 | -13,9% / -17,8% / -17,8% | 0 / 0 |
| Conciliação AMD64 nativa 20 · Prévia + confirmação | 3 / 3 | 0,026 / 0,061 / 0,061 | 0,025 / 0,059 / 0,059 | 49,700 / 50,200 | -1,7% / -3,6% / -3,6% | 0 / 0 |
| Conciliação AMD64 nativa 20 · Prévia | 3 / 3 | 0,014 / 0,049 / 0,049 | 0,013 / 0,047 / 0,047 | 49,700 / 50,200 | -3,2% / -4,5% / -4,5% | 0 / 0 |
| Conciliação AMD64 nativa 20 · Confirmação | 3 / 3 | 0,013 / 0,013 / 0,013 | 0,012 / 0,013 / 0,013 | 49,700 / 50,200 | -1,5% / -1,5% / -1,5% | 0 / 0 |
| Conciliação AMD64 nativa 20 · Prévia de reversão | 3 / 3 | 0,010 / 0,011 / 0,011 | 0,011 / 0,011 / 0,011 | 49,700 / 50,200 | +2,8% / -8,3% / -8,3% | 0 / 0 |
| Conciliação AMD64 nativa 20 · Confirmação de reversão | 3 / 3 | 0,012 / 0,012 / 0,012 | 0,011 / 0,012 / 0,012 | 49,700 / 50,200 | -7,3% / -5,2% / -5,2% | 0 / 0 |
| Conciliação AMD64 nativa 200 · Prévia + confirmação | 3 / 3 | 0,128 / 0,154 / 0,154 | 0,133 / 0,163 / 0,163 | 51,000 / 51,800 | +4,1% / +5,4% / +5,4% | 0 / 0 |
| Conciliação AMD64 nativa 200 · Prévia | 3 / 3 | 0,061 / 0,090 / 0,090 | 0,066 / 0,097 / 0,097 | 51,000 / 51,800 | +7,7% / +7,3% / +7,3% | 0 / 0 |
| Conciliação AMD64 nativa 200 · Confirmação | 3 / 3 | 0,066 / 0,067 / 0,067 | 0,067 / 0,067 / 0,067 | 51,000 / 51,800 | +1,1% / +0,8% / +0,8% | 0 / 0 |
| Conciliação AMD64 nativa 200 · Prévia de reversão | 3 / 3 | 0,045 / 0,045 / 0,045 | 0,046 / 0,046 / 0,046 | 51,000 / 51,800 | +0,5% / +1,0% / +1,0% | 0 / 0 |
| Conciliação AMD64 nativa 200 · Confirmação de reversão | 3 / 3 | 0,054 / 0,054 / 0,054 | 0,057 / 0,057 / 0,057 | 51,000 / 51,800 | +5,0% / +4,6% / +4,6% | 0 / 0 |
| Conciliação AMD64 nativa 500 · Prévia + confirmação | 3 / 3 | 0,298 / 0,320 / 0,320 | 0,300 / 0,329 / 0,329 | 54,300 / 54,000 | +0,8% / +2,7% / +2,7% | 0 / 0 |
| Conciliação AMD64 nativa 500 · Prévia | 3 / 3 | 0,142 / 0,165 / 0,165 | 0,143 / 0,172 / 0,172 | 54,300 / 54,000 | +0,9% / +4,3% / +4,3% | 0 / 0 |
| Conciliação AMD64 nativa 500 · Confirmação | 3 / 3 | 0,155 / 0,156 / 0,156 | 0,157 / 0,159 / 0,159 | 54,300 / 54,000 | +1,4% / +1,8% / +1,8% | 0 / 0 |
| Conciliação AMD64 nativa 500 · Prévia de reversão | 3 / 3 | 0,114 / 0,122 / 0,122 | 0,115 / 0,127 / 0,127 | 54,300 / 54,000 | +0,7% / +4,9% / +4,9% | 0 / 0 |
| Conciliação AMD64 nativa 500 · Confirmação de reversão | 3 / 3 | 0,127 / 0,128 / 0,128 | 0,132 / 0,134 / 0,134 | 54,300 / 54,000 | +3,7% / +4,5% / +4,5% | 0 / 0 |
| Conciliação AMD64 nativa 1200 · Prévia + confirmação | 3 / 3 | 0,718 / 0,744 / 0,744 | 0,776 / 0,829 / 0,829 | 61,900 / 62,100 | +8,1% / +11,4% / +11,4% | 0 / 0 |
| Conciliação AMD64 nativa 1200 · Prévia | 3 / 3 | 0,350 / 0,364 / 0,364 | 0,377 / 0,423 / 0,423 | 61,900 / 62,100 | +7,6% / +16,3% / +16,3% | 0 / 0 |
| Conciliação AMD64 nativa 1200 · Confirmação | 3 / 3 | 0,378 / 0,394 / 0,394 | 0,406 / 0,407 / 0,407 | 61,900 / 62,100 | +7,4% / +3,2% / +3,2% | 0 / 0 |
| Conciliação AMD64 nativa 1200 · Prévia de reversão | 3 / 3 | 0,263 / 0,283 / 0,283 | 0,285 / 0,293 / 0,293 | 61,900 / 62,100 | +8,6% / +3,5% / +3,5% | 0 / 0 |
| Conciliação AMD64 nativa 1200 · Confirmação de reversão | 3 / 3 | 0,315 / 0,330 / 0,330 | 0,346 / 0,412 / 0,412 | 61,900 / 62,100 | +10,1% / +25,0% / +25,0% | 0 / 0 |
| Conciliação AMD64 nativa 2000 · Prévia + confirmação | 3 / 3 | 1,279 / 1,306 / 1,306 | 1,303 / 1,308 / 1,308 | 72,600 / 73,500 | +1,9% / +0,2% / +0,2% | 0 / 0 |
| Conciliação AMD64 nativa 2000 · Prévia | 3 / 3 | 0,621 / 0,636 / 0,636 | 0,631 / 0,637 / 0,637 | 72,600 / 73,500 | +1,6% / +0,2% / +0,2% | 0 / 0 |
| Conciliação AMD64 nativa 2000 · Confirmação | 3 / 3 | 0,651 / 0,685 / 0,685 | 0,666 / 0,677 / 0,677 | 72,600 / 73,500 | +2,3% / -1,1% / -1,1% | 0 / 0 |
| Conciliação AMD64 nativa 2000 · Prévia de reversão | 3 / 3 | 0,458 / 0,459 / 0,459 | 0,439 / 0,452 / 0,452 | 72,600 / 73,500 | -4,1% / -1,6% / -1,6% | 0 / 0 |
| Conciliação AMD64 nativa 2000 · Confirmação de reversão | 3 / 3 | 0,545 / 0,545 / 0,545 | 0,548 / 0,555 / 0,555 | 72,600 / 73,500 | +0,6% / +1,8% / +1,8% | 0 / 0 |
| Conciliação AMD64 · repetição 1200 · Prévia + confirmação | 7 / 7 | 0,785 / 0,872 / 0,872 | 0,784 / 0,819 / 0,819 | 62,600 / 62,100 | -0,1% / -6,1% / -6,1% | 0 / 0 |
| Conciliação AMD64 · repetição 1200 · Prévia | 7 / 7 | 0,386 / 0,439 / 0,439 | 0,383 / 0,398 / 0,398 | 62,600 / 62,100 | -0,9% / -9,3% / -9,3% | 0 / 0 |
| Conciliação AMD64 · repetição 1200 · Confirmação | 7 / 7 | 0,408 / 0,444 / 0,444 | 0,406 / 0,424 / 0,424 | 62,600 / 62,100 | -0,3% / -4,5% / -4,5% | 0 / 0 |
| Conciliação AMD64 · repetição 1200 · Prévia de reversão | 7 / 7 | 0,283 / 0,300 / 0,300 | 0,283 / 0,307 / 0,307 | 62,600 / 62,100 | +0,0% / +2,4% / +2,4% | 0 / 0 |
| Conciliação AMD64 · repetição 1200 · Confirmação de reversão | 7 / 7 | 0,350 / 0,429 / 0,429 | 0,350 / 0,371 / 0,371 | 62,600 / 62,100 | +0,2% / -13,4% / -13,4% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Grupos REST | 5 / 5 | 0,092 / 0,096 / 0,096 | 0,094 / 0,098 / 0,098 | 56,500 / 56,300 | +1,9% / +2,8% / +2,8% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Cobertura REST | 5 / 5 | 0,092 / 0,093 / 0,093 | 0,094 / 0,094 / 0,094 | 56,500 / 56,300 | +1,9% / +1,4% / +1,4% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Grupos MCP | 5 / 5 | 0,096 / 0,117 / 0,117 | 0,097 / 0,122 / 0,122 | 56,500 / 56,300 | +1,3% / +3,8% / +3,8% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Prévia | 5 / 5 | 0,281 / 0,281 / 0,281 | 0,283 / 0,285 / 0,285 | 56,500 / 56,300 | +0,7% / +1,4% / +1,4% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Confirmação | 5 / 5 | 0,241 / 0,242 / 0,242 | 0,243 / 0,248 / 0,248 | 56,500 / 56,300 | +0,8% / +2,3% / +2,3% | 0 / 0 |
| Classificação ARM64 nativa 2000 · Reversão | 5 / 5 | 0,064 / 0,064 / 0,064 | 0,063 / 0,065 / 0,065 | 56,500 / 56,300 | -1,4% / +0,4% / +0,4% | 0 / 0 |
| Conciliação ARM64 nativa 20 · Prévia + confirmação | 5 / 5 | 0,022 / 0,052 / 0,052 | 0,022 / 0,056 / 0,056 | 50,300 / 50,400 | -0,0% / +7,7% / +7,7% | 0 / 0 |
| Conciliação ARM64 nativa 20 · Prévia | 5 / 5 | 0,011 / 0,041 / 0,041 | 0,011 / 0,045 / 0,045 | 50,300 / 50,400 | +0,5% / +9,4% / +9,4% | 0 / 0 |
| Conciliação ARM64 nativa 20 · Confirmação | 5 / 5 | 0,011 / 0,011 / 0,011 | 0,011 / 0,011 / 0,011 | 50,300 / 50,400 | +0,5% / +1,2% / +1,2% | 0 / 0 |
| Conciliação ARM64 nativa 20 · Prévia de reversão | 5 / 5 | 0,010 / 0,010 / 0,010 | 0,010 / 0,010 / 0,010 | 50,300 / 50,400 | -0,2% / +1,3% / +1,3% | 0 / 0 |
| Conciliação ARM64 nativa 20 · Confirmação de reversão | 5 / 5 | 0,010 / 0,010 / 0,010 | 0,010 / 0,010 / 0,010 | 50,300 / 50,400 | +0,5% / -0,6% / -0,6% | 0 / 0 |
| Conciliação ARM64 nativa 2000 · Prévia + confirmação | 5 / 5 | 0,786 / 0,819 / 0,819 | 0,781 / 0,811 / 0,811 | 73,700 / 74,300 | -0,7% / -1,0% / -1,0% | 0 / 0 |
| Conciliação ARM64 nativa 2000 · Prévia | 5 / 5 | 0,376 / 0,415 / 0,415 | 0,380 / 0,412 / 0,412 | 73,700 / 74,300 | +1,0% / -0,8% / -0,8% | 0 / 0 |
| Conciliação ARM64 nativa 2000 · Confirmação | 5 / 5 | 0,413 / 0,414 / 0,414 | 0,410 / 0,415 / 0,415 | 73,700 / 74,300 | -0,6% / +0,1% / +0,1% | 0 / 0 |
| Conciliação ARM64 nativa 2000 · Prévia de reversão | 5 / 5 | 0,282 / 0,283 / 0,283 | 0,278 / 0,286 / 0,286 | 73,700 / 74,300 | -1,5% / +1,2% / +1,2% | 0 / 0 |
| Conciliação ARM64 nativa 2000 · Confirmação de reversão | 5 / 5 | 0,325 / 0,335 / 0,335 | 0,325 / 0,333 / 0,333 | 73,700 / 74,300 | +0,0% / -0,4% / -0,4% | 0 / 0 |
| Consultas de classificação AMD64 nativa 2000 · Grupos REST | 3 / 3 | 0,147 / 0,148 / 0,148 | 0,153 / 0,157 / 0,157 | 51,200 / 51,500 | +4,2% / +6,6% / +6,6% | 0 / 0 |
| Consultas de classificação AMD64 nativa 2000 · Cobertura REST | 3 / 3 | 0,151 / 0,152 / 0,152 | 0,152 / 0,154 / 0,154 | 51,200 / 51,500 | +0,3% / +1,2% / +1,2% | 0 / 0 |
| Consultas de classificação AMD64 nativa 2000 · Grupos MCP | 3 / 3 | 0,154 / 0,157 / 0,157 | 0,153 / 0,158 / 0,158 | 51,200 / 51,500 | -1,1% / +1,0% / +1,0% | 0 / 0 |

Os pares concorrentes incluem a mesma consulta anual, duas consultas anuais distintas, anual com mensal e anual com prévia. Coleta sintética concorrente, falha recuperável, scheduler e reinício têm evidência funcional nas suítes. Eles não integram as medidas de latência de consulta acima. A medida física no Raspberry Pi depende de homologação em operação.

## Execução

Use `tests/benchmark_open_finance_bulk.py bulk --records N --samples 3` para classificação e `tests/benchmark_finance_phase35.py reconciliation --count N --samples 3` para conciliação. Para regras use o mesmo arquivo com `rules --count 50 --samples 3`. A projeção usa `tests/benchmark_open_finance_adjusted.py` em cenários anuais, mensais e de prévia. Execute a série em cada imagem com os mesmos fixtures e sem providers reais.
## Decisão sobre o limite de 20%

A primeira série emulada mostrou picos na classificação de 2.000 registros, na conciliação de 20 e na reversão de 2.000. As repetições em ordem invertida ficaram abaixo de 20% na classificação de 2.000 e na conciliação de 20, em todas as etapas. Em AMD64 nativo, a repetição com sete amostras do lote de 1.200 também ficou abaixo de 20% em todas as etapas.

Na primeira série emulada da reversão de 2.000, as medianas melhoraram e o máximo aumentou 44,9% na prévia e 49,9% na confirmação. A rodada nativa ARM64 da revisão final mediu p95 de 0,283 s para 0,286 s na prévia e de 0,335 s para 0,333 s na confirmação, com cinco amostras de cada versão. Os picos continuam registrados como risco de cauda na emulação. A amostra e a ausência de repetição nessa arquitetura nativa sustentam a decisão de avançar com uma candidata isolada. A latência física e a publicação regular ficam sujeitas ao gate operacional. [Benchmark ARM64 nativo](https://github.com/ildegardes/finance-v2-ha/actions/runs/47695425423)

A série emulada e as medições locais AMD64 usaram a implementação de `de7cd95`. A revisão `9bf0a9c` acrescentou o cursor de achados de estorno na prévia. A comparação ARM64 nativa cobre essa revisão final. O gatilho manual da CI recebe o SHA integral de referência em `arm64_benchmark_baseline`.
