package com.bozidar.tms.task_service.config;

import org.springframework.amqp.core.FanoutExchange;
import org.springframework.amqp.support.converter.JacksonJsonMessageConverter;
import org.springframework.amqp.support.converter.MessageConverter;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;

@Configuration
@Profile("!dapr")
public class RabbitConfig {

    @Bean
    public FanoutExchange taskEventsExchange(@Value("${app.rabbitmq.exchanges.task-events}") String exchange) {
        return new FanoutExchange(exchange);
    }

    @Bean
    public MessageConverter rabbitMessageConverter() {
        return new JacksonJsonMessageConverter();
    }
}
