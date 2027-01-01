# Clorador

Vida útil da pastilha de cloro para o Home Assistant, calculada pela água que passou
pelo clorador. Mostra quanto resta, prevê a data da troca e aprende o rendimento real
a cada pastilha.

> A integração **estima** o desgaste da pastilha; não mede o cloro. Confira o cloro
> residual da água periodicamente com um kit de teste.

## Instalação

**HACS:** menu → *Repositórios personalizados* → adicione este repositório como
*Integração* → instale **Clorador** → reinicie o Home Assistant.

**Manual:** copie `custom_components/clorador` para a pasta `custom_components` do seu
Home Assistant e reinicie.

Requer Home Assistant 2026.2 ou mais novo.

## Configuração

*Configurações → Dispositivos e serviços → Adicionar integração → Clorador.*

- **Medidores:** um ou mais sensores de volume acumulado (m³, L) ou de vazão (L/min,
  m³/h). Os consumos são **somados**. Se dois medidores estão na mesma linha, um depois
  do outro, escolha só um. De cada válvula, escolha só um sensor; prefira o de volume,
  porque a vazão não conta a água que passa com o Home Assistant desligado.
- **Pastilha:** peso, quantidade por carga e teor de cloro ativo do rótulo.
- **Dose:** só serve para a estimativa inicial. Se você já sabe quantos m³ uma carga
  rende, preencha *Rendimento conhecido*.
- **Quanto resta da pastilha atual:** abaixo de 100%, este primeiro ciclo não entra no
  aprendizado.

## No dia a dia

Ao trocar a pastilha:

1. Se ainda sobrava pastilha, informe antes em *Sobra da pastilha na troca* (%).
2. Aperte **Troquei a pastilha**. Foi sem querer? Use *Desfazer última troca*.

Ao medir o cloro, lance em *Cloro residual medido*. Se ficar abaixo do mínimo ajustado
(0,5 mg/L de fábrica), o alerta *Cloro residual baixo* liga. A troca limpa essa medição.

O alerta *Trocar pastilha* liga com 15% de vida útil ou 5 dias restantes; os dois
limites são ajustáveis no dispositivo.

## Como calcula

- Rendimento inicial (m³) = peso total (g) × cloro ativo ÷ dose (mg/L).
  Ex.: 200 g × 90% ÷ 2 mg/L = 90 m³.
- Rendimento aprendido = mediana das 3 últimas trocas, em m³ por grama, descontada a
  sobra. Trocas com menos de 10% do consumo esperado ou mais de 80% de sobra não contam.
- Previsão = água restante ÷ consumo médio dos últimos 14 dias (ajustável). Aparece
  depois de um dia de medição.

Mudou a regulagem do clorador? O rendimento muda junto e leva cerca de duas trocas para
ser reaprendido.

## Aviso no Telegram

```yaml
alias: Clorador - avisar troca da pastilha
triggers:
  - trigger: state
    entity_id: binary_sensor.clorador_trocar_pastilha
    from: "off"
    to: "on"
  - trigger: time
    at: "09:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.clorador_trocar_pastilha
    state: "on"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.SEU_TELEGRAM
    data:
      message: >
        Pastilha do clorador com
        {{ states('sensor.clorador_vida_util_da_pastilha') | float(0) | round }}%.
        Previsão de troca: {{ states('sensor.clorador_previsao_de_troca') }}.
mode: single
```

Confira os nomes das entidades no seu dispositivo; eles dependem do nome escolhido.
O aviso se repete às 9h até a troca; remova o gatilho `time` se quiser só um.

## Desenvolvimento

```
pip install -r requirements_test.txt
ruff check . && ruff format --check . && pytest
```

Para lançar uma versão, aumente `version` no `manifest.json`: com os testes passando em
`main`, a tag e o release são criados sozinhos.
