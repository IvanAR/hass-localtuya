# Controle IR: Switch e Climate mapeados

Esta página explica como transformar os comandos guardados em um controle IR do LocalTuya em entidades do Home Assistant: uma **switch** de ligar/desligar e uma **climate** com modos e ventoinha.

O recurso funciona com **qualquer marca** de aparelho. O LocalTuya não conhece o código IR de cada marca: ele apenas guarda códigos nomeados (`device` + `command`) e os envia por `remote.send_command`. As entidades mapeadas traduzem uma escolha da interface (ligar, desligar, `cool`, `heat`, ventoinha) para esses nomes. O código IR em si precisa existir no banco de comandos do seu controle IR.

## Pré-requisitos

Antes de criar as entidades, o controle IR já deve estar configurado no LocalTuya e possuir os comandos necessários:

- uma entidade `remote.*` do LocalTuya (ex.: `remote.controle_universal_inteligente`);
- os comandos IR aprendidos ou adicionados ao banco do controle, com nomes conhecidos;
- o nome do dispositivo usado nos comandos (`device`), por exemplo `xion_sala` ou `gree_quarto`.

Você pode ver os comandos existentes pelo próprio serviço `remote.send_command`: se usar um comando que não existe, a mensagem de erro lista os comandos disponíveis para aquele device. Para aprender um comando novo pela interface:

```yaml
action: remote.learn_command
target:
  entity_id: remote.controle_universal_inteligente
data:
  device: xion_sala
  command: temp_up
  timeout: 30
```

Também é possível adicionar um código bruto com `localtuya.remote_add_code` (veja [Services](../ha_services.md)).

!!! warning "Nomes dos comandos"
    Os nomes são exatamente os que estão no banco do controle (diferenciam maiúsculas e minúsculas). Use o mesmo valor em `device` e nos nomes de comando que já funcionam em `remote.send_command`.

## Como o mapeamento funciona

Cada entidade mapeada guarda uma pequena tabela de tradução:

| Na interface | Vira chamada IR |
|---|---|
| Ligar (`turn_on`) | `remote.send_command` com `device` + `command_on` |
| Desligar (`turn_off`) | `remote.send_command` com `device` + `command_off` |
| Modo `cool`, ventoinha `low` | comando definido em `cool -> low` |
| Modo `heat`, ventoinha `high` | comando definido em `heat -> high` |

A entidade também:

- liga automaticamente a entidade `remote` antes de enviar o comando, se ela estiver desligada;
- fica `unavailable` enquanto a entidade `remote` estiver indisponível e volta sozinha quando ela retorna;
- tem estado **assumido** (otimista): como IR é um caminho de mão única, o Home Assistant registra a última escolha enviada. Se alguém usar o controle físico, o HA não fica sabendo.

## 1. Mapear ligar/desligar: IR Switch (Remote)

Use quando basta uma entidade de dois estados (ligar/desligar) — serve para ar-condicionado, TV, ventilador, etc.

1. Abra **Configurações > Dispositivos e serviços > Local Tuya > Configurar**.
2. Escolha **Reconfigurar dispositivo existente**.
3. Selecione o dispositivo do controle IR (ex.: **Controle Universal Inteligente**).
4. Na tela **Configurar conectividade do dispositivo**, role até o final, marque **Adicionar nova(s) entidade(s)** e envie. Deixe as entidades existentes marcadas.
5. Na tela **Seleção do tipo de entidade**, escolha **IR Switch (Remote)**.
6. Preencha a tela **Configurar Switch IR**:

| Campo | Exemplo (ar da sala) |
|---|---|
| Nome amigável | `Ar condicionado sala - Power` |
| Entidade remote IR | `remote.controle_universal_inteligente` |
| Nome do dispositivo no LocalTuya | `xion_sala` |
| Comando ON | `power` |
| Comando OFF | `off` |

Ao salvar, a integração recarrega e cria uma entidade `switch.*`.

Para uma TV, use os comandos de ligar/desligar cadastrados naquele controle e o nome do device correspondente.

## 2. Mapear modos e ventoinha: IR Climate (Remote)

Use quando o aparelho tem modos de operação e ventoinha (tipicamente ar-condicionado).

O caminho é o mesmo até a seleção do tipo de entidade:

1. Edite o dispositivo do controle IR e marque **Adicionar nova(s) entidade(s)**.
2. Escolha **IR Climate (Remote)**.
3. Preencha a tela **Configurar Clima IR**:

| Campo | Exemplo (Xion Sala) |
|---|---|
| Nome amigável | `Xion Sala IR` |
| Entidade remote IR | `remote.controle_universal_inteligente` |
| Nome do dispositivo no LocalTuya | `xion_sala` |
| Comando OFF | `off` |
| Modos de ventoinha | `auto,low,medium,high` |
| Mapa de comandos | ver abaixo |
| Comando temperatura + (opcional) | `temp_up` |
| Comando temperatura - (opcional) | `temp_down` |
| Temperatura mínima | `16` |
| Temperatura máxima | `30` |
| Passo de temperatura | `1` |
| Temperatura inicial assumida | `18` |

Os campos de temperatura são opcionais. Preencha **os dois comandos** (subir e descer) para habilitar o `target_temperature`; se deixar os dois em branco a entidade continua só com `off`/modos/ventoinha.

O **mapa de comandos** é um objeto YAML/JSON no formato:

```yaml
modo:
  ventoinha: nome_do_comando_ir
```

Os modos aceitos são `auto`, `cool`, `heat`, `dry`, `fan_only` e `heat_cool`. As chaves de ventoinha precisam ser exatamente as mesmas informadas em **Modos de ventoinha**.

### Exemplo: Xion Sala

```yaml
cool:
  auto: power
  low: fan
  medium: fan2
  high: fan3
heat:
  auto: heat_auto2
  low: heat1
  medium: heat2
  high: heat3b
```

### Exemplo: Gree Quarto

No dispositivo `gree_quarto`:

```yaml
cool:
  auto: cool_auto
  low: cool_low
  medium: cool_medium
  high: cool_high
heat:
  auto: heat_auto
  low: heat_low
  medium: heat_medium
  high: heat_high
```

### O que a entidade climate expõe

- `hvac_modes`: `off` mais os modos definidos no mapa (`cool`, `heat`, etc.);
- `fan_modes`: a lista informada em **Modos de ventoinha**;
- `off` envia o **Comando OFF**;
- escolher um modo ou ventoinha envia o comando da combinação `modo -> ventoinha`;
- ligar a partir de `off` usa o último modo usado (ou o primeiro do mapa);
- com **Comando temperatura +** e **Comando temperatura -** preenchidos, expõe `target_temperature` entre a mínima e a máxima com o passo configurado.

Ao definir uma temperatura alvo, a entidade calcula a diferença em relação à temperatura assumida atual e envia o comando de subir ou descer repetidas vezes (ex.: de 18 °C para 20 °C com passo 1 envia `temp_up` duas vezes). A temperatura alvo é restaurada no restart.

!!! note "Comandos de temperatura"
    Os comandos de temperatura são relativos ao estado atual do ar-condicionado e precisam existir no banco do controle IR (aprenda `temp_up` e `temp_down` com o controle físico ou adicione os códigos). Em aparelhos cujo protocolo IR envia o estado completo, teste se o comando aprendido de `+`/`-` funciona a partir de temperaturas diferentes; se não funcionar, será necessário usar comandos absolutos por temperatura (ainda não suportados nesta versão).

## Outras marcas e comandos

O nome dos comandos é livre: `power`, `cool_low`, `heat_auto`, `tv_on`, etc. Cada aparelho pode ter seu próprio mapa na mesma entidade climate ou em entidades separadas.

Para uma marca nova:

1. Verifique se o controle IR já tem os comandos necessários (aprenda-os ou adicione-os);
2. Descubra os nomes exatos dos comandos para cada modo/ventoinha;
3. Crie a entidade e informe o mapa com esses nomes.

Não é necessário alterar código para adicionar uma marca nova — só o mapa na UI. Se um comando não existir, o envio falha e a mensagem de erro do `remote.send_command` mostra a lista de comandos disponíveis daquele device.

## Substituindo configurações antigas

Se você já controlava o aparelho com `template climate`, scripts e `input_select`/`input_boolean` (ex.: pacotes `xion_climate.yaml` e `gree_climate.yaml`), pode manter as duas opções durante o teste. Depois de validar os comandos fisicamente, remova as entidades antigas para não ficar com dois controles do mesmo aparelho.

## Solução de problemas

- **Entidade `unavailable`**: confira se a entidade `remote` vinculada existe e está disponível. Quando o controle IR reconecta, a entidade mapeada volta a ficar disponível.
- **Erro de comando não encontrado**: o nome em ON/OFF ou no mapa não existe no device; compare com a lista mostrada pela mensagem de erro do `remote.send_command`.
- **O estado não muda com o controle físico**: é esperado; o estado é assumido. Use a própria entidade para controlar ou adapte o mapeamento.
- **A entidade não apareceu**: depois de salvar, aguarde o reload do LocalTuya e verifique os logs em **Configurações > Sistema > Logs** filtrando por `localtuya`.
