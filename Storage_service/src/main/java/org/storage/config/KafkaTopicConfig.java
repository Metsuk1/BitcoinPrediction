package org.storage.config;

import org.apache.kafka.clients.admin.NewTopic;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.config.TopicBuilder;

@Configuration
public class KafkaTopicConfig {

    @Bean
    public NewTopic marketTickersTopic(
            @Value("${app.kafka.market-tickers-topic:market.tickers}") String topicName
    ) {
        return TopicBuilder.name(topicName)
                .partitions(1)
                .replicas(1)
                .build();
    }

    @Bean
    public NewTopic marketOrderBookTopic() {
        return TopicBuilder.name("market.order-book")
                .partitions(1)
                .replicas(1)
                .build();
    }

    @Bean
    public NewTopic marketOpenInterestTopic() {
        return TopicBuilder.name("market.open-interest")
                .partitions(1)
                .replicas(1)
                .build();
    }
}
